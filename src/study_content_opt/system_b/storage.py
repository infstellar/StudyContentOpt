"""System B 文件存储模块。

作用：
    使用本地 JSON/JSONL 文件保存课程级问题记录、问题分析、会话、学习者画像，
    并保存材料级 `material_enrichment.json` overlay 与自动概念图资源。

调用场景：
    `LearnerProfileService` 通过课程级分片读写证据数据；System B material
    enrichment service 通过材料级分片追加 overlay patch、tool run、generated asset
    和 diagnostics。
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from study_content_opt.material_editing.models import LinePatchRecord
from study_content_opt.system_b.models import (
    ConversationDetail,
    ConversationMessage,
    ConversationRecord,
    LearnerProfile,
    QuestionAnalysis,
    QuestionRecord,
    SystemBGeneratedAsset,
    SystemBMaterialEnrichmentOverlay,
    SystemBToolRun,
    SystemBValidationIssue,
)

_ModelT = TypeVar("_ModelT", bound=BaseModel)


class SystemBStorageConflictError(RuntimeError):
    """System B 存储冲突错误。

    作用：
        表示按全局 ID 兼容查询时，在多个课程分片中发现同一记录。

    调用场景：
        仅按 `conversation_id` 查询详情且多分片命中时抛出。
    """


class MaterialOverlayStaleError(RuntimeError):
    """材料级 overlay stale 错误。

    作用：
        表示 overlay 记录的 base material fingerprint 与当前 stable material 不一致。

    调用场景：
        System B enrichment 追加 patch 前校验 base fingerprint 失败时抛出。
    """


class MaterialOverlayConflictError(RuntimeError):
    """材料级 overlay 并发冲突错误。

    作用：
        表示读取 overlay 后，写回前已有其他进程修改了同一文件。

    调用场景：
        事务式写入 overlay 时检测到文件内容 hash 变化后抛出。
    """


@dataclass(frozen=True)
class MaterialOverlayUpdateState:
    """材料级 overlay 事务写入状态。

    作用：
        保存一次读取时的 overlay 模型、文件路径和内容 hash，用于写回前检查并发修改。

    调用场景：
        enrichment executor 读取 overlay、构造 patch batch 后，调用写回接口时传入。
    """

    material_key: str
    path: Path
    overlay: SystemBMaterialEnrichmentOverlay
    content_hash: str | None


_PENDING_BASE_FINGERPRINT = "__pending_base_fingerprint__"


class SystemBFileStorage:
    """System B 本地文件存储。

    作用：
        封装 `artifacts/system_b/` 下课程级问题、分析、会话、画像文件，以及
        材料级 enrichment overlay 的读写细节。

    核心字段含义：
        `data_dir` 是数据目录；`questions_path` 与 `analyses_path` 是追加写入 JSONL；
        `conversations_path` 与 `conversation_messages_path` 记录显式会话；
        `profiles_path` 是按课程分类画像作用域索引的当前画像 JSON；
        `_system_b_material_path_resolver` 按稳定 material_key 解析单材料 overlay 目录。

    调用场景：
        webapp 创建 `LearnerProfileService` 时注入该对象；自动概念图 executor
        写入 `artifacts/system_b/<course_id>/<sub_id>/material_enrichment.json` 时复用。
    """

    def __init__(
        self,
        data_dir: Path,
        *,
        system_b_path_resolver: Callable[[str], str] | None = None,
        system_b_material_path_resolver: Callable[[str], str] | None = None,
    ) -> None:
        """初始化并确保数据目录存在。

        关键输入输出：
            `system_b_path_resolver` 为空时沿用单目录存储；
            非空时按 `profile_scope_id` 解析课程分片子目录。
            `system_b_material_path_resolver` 用于按稳定 material_key 解析材料级
            overlay 目录，不影响课程级画像和问题文件。
        """

        self.data_dir = data_dir
        self._system_b_path_resolver = system_b_path_resolver
        self._system_b_material_path_resolver = system_b_material_path_resolver
        self.questions_path = self.data_dir / "questions.jsonl"
        self.analyses_path = self.data_dir / "analyses.jsonl"
        self.conversations_path = self.data_dir / "conversations.jsonl"
        self.conversation_messages_path = self.data_dir / "conversation_messages.jsonl"
        self.profiles_path = self.data_dir / "profiles.json"
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def append_question(self, record: QuestionRecord) -> None:
        """追加保存一条问题记录。"""

        self._append_jsonl(self._path_for_scope("questions.jsonl", record.profile_scope_id), record)

    def get_question(self, question_id: str) -> QuestionRecord | None:
        """按问题 ID 读取问题记录。"""

        for record in self._read_jsonl_all("questions.jsonl", QuestionRecord):
            if record.question_id == question_id:
                return record
        return None

    def list_questions(
        self,
        *,
        profile_scope_id: str,
    ) -> list[QuestionRecord]:
        """按画像作用域读取问题记录列表。"""

        return [
            record
            for record in self._read_jsonl(
                self._path_for_scope("questions.jsonl", profile_scope_id),
                QuestionRecord,
            )
            if record.profile_scope_id == profile_scope_id
        ]

    def append_analysis(self, analysis: QuestionAnalysis) -> None:
        """追加保存一条问题分析记录。"""

        self._append_jsonl(
            self._path_for_scope("analyses.jsonl", analysis.profile_scope_id),
            analysis,
        )

    def append_conversation(self, conversation: ConversationRecord) -> None:
        """追加保存一条会话元数据记录。"""

        self._append_jsonl(
            self._path_for_scope("conversations.jsonl", conversation.profile_scope_id),
            conversation,
        )

    def append_conversation_message(self, message: ConversationMessage) -> None:
        """追加保存一条会话消息记录。"""

        conversation = self.get_conversation(message.conversation_id)
        path = (
            self._path_for_scope("conversation_messages.jsonl", conversation.profile_scope_id)
            if conversation is not None
            else self.conversation_messages_path
        )
        self._append_jsonl(path, message)

    def get_conversation(self, conversation_id: str) -> ConversationRecord | None:
        """按会话 ID 读取最新一条会话元数据。"""

        matched = [
            item
            for item in self._read_jsonl_all("conversations.jsonl", ConversationRecord)
            if item.conversation_id == conversation_id
        ]
        matched_scope_ids = {item.profile_scope_id for item in matched}
        if len(matched_scope_ids) > 1:
            raise SystemBStorageConflictError(
                f"conversation_id is present in multiple course partitions: {conversation_id}"
            )
        if matched:
            return matched[-1]
        return self._build_legacy_conversation(conversation_id)

    def get_section_conversation(
        self,
        *,
        profile_scope_id: str,
        section_id: str,
    ) -> ConversationRecord | None:
        """按画像作用域和 section 读取当前唯一会话。"""

        matched = [
            item
            for item in self._read_jsonl(
                self._path_for_scope("conversations.jsonl", profile_scope_id),
                ConversationRecord,
            )
            if item.profile_scope_id == profile_scope_id
            and item.anchor.section_id == section_id
        ]
        if matched:
            return matched[-1]
        return self._build_legacy_section_conversation(
            profile_scope_id=profile_scope_id,
            section_id=section_id,
        )

    def list_material_conversations(
        self,
        *,
        profile_scope_id: str,
    ) -> list[ConversationRecord]:
        """按课程分类画像作用域列出全部最新会话。

        作用：
            把追加式 JSONL 中同一 conversation 的多次元数据写入压缩为最新状态，
            并按最近活跃时间倒序返回，供课程级历史侧栏展示。

        关键输入输出：
            输入为画像作用域；输出当前课程分类下的会话摘要列表。

        调用场景：
            webapp 课程级会话列表接口和 service 历史查询方法调用。
        """

        latest_by_id: dict[str, ConversationRecord] = {}
        for item in self._read_jsonl(
            self._path_for_scope("conversations.jsonl", profile_scope_id),
            ConversationRecord,
        ):
            if item.profile_scope_id != profile_scope_id:
                continue
            latest_by_id[item.conversation_id] = item
        return sorted(
            latest_by_id.values(),
            key=lambda item: (item.updated_at, item.created_at, item.conversation_id),
            reverse=True,
        )

    def list_conversation_messages(self, conversation_id: str) -> list[ConversationMessage]:
        """按会话 ID 读取按顺序排列的消息流。"""

        explicit_messages = [
            item
            for item in self._read_conversation_messages(conversation_id)
            if item.conversation_id == conversation_id
        ]
        if explicit_messages:
            return sorted(explicit_messages, key=lambda item: item.message_order)
        return self._build_legacy_messages(conversation_id)

    def get_conversation_detail(self, conversation_id: str) -> ConversationDetail | None:
        """读取完整会话详情。"""

        conversation = self.get_conversation(conversation_id)
        if conversation is None:
            return None
        return ConversationDetail(
            conversation=conversation,
            messages=self.list_conversation_messages(conversation_id),
        )

    def get_analysis_for_question(self, question_id: str) -> QuestionAnalysis | None:
        """读取某个问题最新的一条分析记录。"""

        matched = [
            item
            for item in self._read_jsonl_all("analyses.jsonl", QuestionAnalysis)
            if item.question_id == question_id
        ]
        return matched[-1] if matched else None

    def list_analyses(
        self,
        *,
        profile_scope_id: str,
        completed_only: bool = False,
    ) -> list[QuestionAnalysis]:
        """按画像作用域读取问题分析列表。"""

        analyses = [
            analysis
            for analysis in self._read_jsonl(
                self._path_for_scope("analyses.jsonl", profile_scope_id),
                QuestionAnalysis,
            )
            if analysis.profile_scope_id == profile_scope_id
        ]
        if completed_only:
            return [analysis for analysis in analyses if analysis.status == "completed"]
        return analyses

    def save_profile(self, profile: LearnerProfile) -> None:
        """保存当前画像，并按画像作用域覆盖同范围旧画像。"""

        profiles_path = self._path_for_scope("profiles.json", profile.profile_scope_id)
        profiles = self._read_profiles(profiles_path)
        profiles[self._profile_key(profile.profile_scope_id)] = profile.model_dump(mode="json")
        profiles_path.parent.mkdir(parents=True, exist_ok=True)
        profiles_path.write_text(
            json.dumps(profiles, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def get_profile(
        self,
        *,
        profile_scope_id: str,
    ) -> LearnerProfile | None:
        """按画像作用域读取当前画像。"""

        payload = self._read_profiles(
            self._path_for_scope("profiles.json", profile_scope_id)
        ).get(self._profile_key(profile_scope_id))
        if payload is None:
            return None
        return LearnerProfile.model_validate(payload)

    def get_material_enrichment_overlay(
        self,
        material_key: str,
    ) -> SystemBMaterialEnrichmentOverlay | None:
        """读取材料级 System B enrichment overlay。

        作用：
            从 `artifacts/system_b/<course_id>/<sub_id>/material_enrichment.json`
            读取动态增量；文件不存在时返回 None。

        关键输入输出：
            输入为稳定 material_key；输出为 overlay 模型或 None。

        调用场景：
            viewer、System B planner 和 enrichment executor 读取当前动态层时调用。
        """

        path = self._material_enrichment_overlay_path(material_key)
        if not path.exists():
            return None
        return SystemBMaterialEnrichmentOverlay.model_validate(
            json.loads(path.read_text(encoding="utf-8"))
        )

    def save_material_enrichment_overlay(
        self,
        overlay: SystemBMaterialEnrichmentOverlay,
    ) -> Path:
        """原子写入材料级 System B enrichment overlay。

        作用：
            将 overlay JSON 写入材料级目录，并通过同目录临时文件和 `os.replace`
            避免半写入文件被 viewer 或重试进程读到。

        关键输入输出：
            输入为 overlay 模型；输出为最终写入路径。

        调用场景：
            System B enrichment 追加 line patches、tool runs 或 diagnostics 后调用。
        """

        path = self._material_enrichment_overlay_path(overlay.material_key)
        self._atomic_write_json(path, overlay.model_dump(mode="json"))
        return path

    def read_material_enrichment_overlay_for_update(
        self,
        material_key: str,
    ) -> MaterialOverlayUpdateState:
        """读取 overlay 并返回可用于并发检测的写入状态。"""

        path = self._material_enrichment_overlay_path(material_key)
        content_hash = self._file_content_hash(path)
        overlay = self.get_material_enrichment_overlay(material_key)
        if overlay is None:
            overlay = SystemBMaterialEnrichmentOverlay(
                material_key=material_key,
                material_id=material_key,
                base_material_fingerprint=_PENDING_BASE_FINGERPRINT,
            )
        return MaterialOverlayUpdateState(
            material_key=material_key,
            path=path,
            overlay=overlay,
            content_hash=content_hash,
        )

    def write_material_enrichment_overlay_for_update(
        self,
        *,
        expected_state: MaterialOverlayUpdateState,
        overlay: SystemBMaterialEnrichmentOverlay,
    ) -> Path:
        """在文件未被并发修改时写回 overlay。"""

        current_hash = self._file_content_hash(expected_state.path)
        if current_hash != expected_state.content_hash:
            raise MaterialOverlayConflictError(
                f"material overlay changed during update: {expected_state.material_key}"
            )
        return self.save_material_enrichment_overlay(overlay)

    def append_material_overlay_patch_records(
        self,
        *,
        material_key: str,
        current_base_material_fingerprint: str,
        patches: list[LinePatchRecord],
        tool_runs: list[SystemBToolRun],
        generated_assets: list[SystemBGeneratedAsset],
        validation_issues: list[SystemBValidationIssue],
    ) -> SystemBMaterialEnrichmentOverlay:
        """校验 base fingerprint 后追加 System B overlay 增量。

        作用：
            以读取时文件 hash 为并发基线，追加 patch/tool/asset/diagnostic 增量；
            base fingerprint stale 时拒绝追加 patch 并写入诊断。

        关键输入输出：
            输入为 material_key、当前 base fingerprint 和待追加增量；
            输出为写入后的 overlay。

        调用场景：
            System B concept image executor 成功构造新增 LinePatchRecord 后调用。
        """

        state = self.read_material_enrichment_overlay_for_update(material_key)
        overlay = state.overlay
        if overlay.base_material_fingerprint == _PENDING_BASE_FINGERPRINT:
            overlay = overlay.model_copy(
                update={"base_material_fingerprint": current_base_material_fingerprint}
            )
        if overlay.base_material_fingerprint != current_base_material_fingerprint:
            issue = SystemBValidationIssue(
                code="stale_base_fingerprint",
                message=(
                    "overlay base fingerprint "
                    f"{overlay.base_material_fingerprint} does not match current "
                    f"{current_base_material_fingerprint}"
                ),
                material_key=material_key,
            )
            stale_overlay = overlay.model_copy(
                update={
                    "validation_issues": list(overlay.validation_issues) + [issue],
                }
            )
            self.write_material_enrichment_overlay_for_update(
                expected_state=state,
                overlay=stale_overlay,
            )
            raise MaterialOverlayStaleError(
                f"material overlay base fingerprint is stale: {current_base_material_fingerprint}"
            )
        updated_overlay = overlay.model_copy(
            update={
                "line_patches": list(overlay.line_patches) + patches,
                "tool_runs": list(overlay.tool_runs) + tool_runs,
                "generated_assets": list(overlay.generated_assets) + generated_assets,
                "validation_issues": list(overlay.validation_issues) + validation_issues,
            }
        )
        self.write_material_enrichment_overlay_for_update(
            expected_state=state,
            overlay=updated_overlay,
        )
        return updated_overlay

    def resolve_material_generated_images_dir(self, material_key: str) -> Path:
        """解析材料级自动概念图资源目录。

        作用：
            返回 `generated_images/` 目录路径，并确保它位于稳定 material_key
            对应的 System B 材料级目录下。

        关键输入输出：
            输入为稳定 material_key；输出为本地目录 Path。

        调用场景：
            `draw_concept_image` executor 写入自动解释图时调用。
        """

        return self._material_dir(material_key) / "generated_images"

    def _append_jsonl(self, path: Path, model: BaseModel) -> None:
        """把单个模型追加写入 JSONL 文件。"""

        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(model.model_dump(mode="json"), ensure_ascii=False))
            file.write("\n")

    def _read_jsonl(self, path: Path, model_type: type[_ModelT]) -> list[_ModelT]:
        """读取 JSONL 文件并转换为指定模型列表。"""

        if not path.exists():
            return []
        items: list[_ModelT] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            items.append(model_type.model_validate(json.loads(line)))
        return items

    def _read_jsonl_all(self, filename: str, model_type: type[_ModelT]) -> list[_ModelT]:
        """读取单目录或所有课程分片中的 JSONL 文件。"""

        items: list[_ModelT] = []
        for path in self._candidate_paths(filename):
            items.extend(self._read_jsonl(path, model_type))
        return items

    def _read_conversation_messages(self, conversation_id: str) -> list[ConversationMessage]:
        """读取会话消息，优先定位到 conversation 所属课程分片。"""

        conversation = self.get_conversation(conversation_id)
        if conversation is not None:
            return self._read_jsonl(
                self._path_for_scope(
                    "conversation_messages.jsonl",
                    conversation.profile_scope_id,
                ),
                ConversationMessage,
            )
        return self._read_jsonl_all("conversation_messages.jsonl", ConversationMessage)

    def _read_profiles(self, path: Path) -> dict[str, object]:
        """读取画像索引文件，文件缺失时返回空索引。"""

        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    def _path_for_scope(self, filename: str, profile_scope_id: str) -> Path:
        """按画像作用域解析文件路径。"""

        if self._system_b_path_resolver is None:
            return self.data_dir / filename
        relative_path = self._system_b_path_resolver(profile_scope_id)
        return self.data_dir / relative_path / filename

    def _material_enrichment_overlay_path(self, material_key: str) -> Path:
        """按稳定材料身份解析 overlay 文件路径。"""

        return self._material_dir(material_key) / "material_enrichment.json"

    def _material_dir(self, material_key: str) -> Path:
        """按 material_key 解析材料级 System B 目录。"""

        normalized = material_key.strip()
        if not normalized:
            raise ValueError("material_key must not be blank.")
        if self._system_b_material_path_resolver is None:
            return self.data_dir / normalized
        relative_path = self._system_b_material_path_resolver(normalized)
        return self.data_dir / self._safe_relative_path(relative_path)

    def _safe_relative_path(self, value: str) -> Path:
        """校验 resolver 返回值必须是安全相对路径。"""

        path = Path(value.strip())
        if not value.strip() or path.is_absolute() or ".." in path.parts:
            raise ValueError("System B relative path must stay within data_dir.")
        return path

    def _atomic_write_json(self, path: Path, payload: object) -> None:
        """用同目录临时文件原子替换 JSON 文件。"""

        path.parent.mkdir(parents=True, exist_ok=True)
        encoded = json.dumps(payload, ensure_ascii=False, indent=2)
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as file:
            temp_path = Path(file.name)
            file.write(encoded)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_path, path)

    def _file_content_hash(self, path: Path) -> str | None:
        """计算文件内容 hash，文件缺失时返回 None。"""

        if not path.exists():
            return None
        return sha256(path.read_bytes()).hexdigest()

    def _candidate_paths(self, filename: str) -> list[Path]:
        """列出读取单条记录时需要扫描的候选文件。"""

        if self._system_b_path_resolver is None:
            return [self.data_dir / filename]
        return sorted(self.data_dir.rglob(filename))

    def _profile_key(self, profile_scope_id: str) -> str:
        """生成画像隔离键。"""

        return profile_scope_id

    def _build_legacy_conversation(self, conversation_id: str) -> ConversationRecord | None:
        """把旧问题记录视作隐式单消息会话。"""

        if not conversation_id.startswith("legacy::"):
            return None
        question_id = conversation_id.removeprefix("legacy::")
        record = self.get_question(question_id)
        if record is None:
            return None
        return ConversationRecord(
            conversation_id=conversation_id,
            created_at=record.created_at,
            updated_at=record.created_at,
            profile_scope_id=record.profile_scope_id,
            material_key=record.material_key,
            material_id=record.material_id,
            anchor=record.anchor,
            message_count=1,
        )

    def _build_legacy_section_conversation(
        self,
        *,
        profile_scope_id: str,
        section_id: str,
    ) -> ConversationRecord | None:
        """从旧问题记录推导某个 section 的隐式单消息会话。"""

        matched = [
            item
            for item in self.list_questions(
                profile_scope_id=profile_scope_id,
            )
            if item.anchor.section_id == section_id
            and item.conversation_id is None
        ]
        if not matched:
            return None
        latest = matched[-1]
        return ConversationRecord(
            conversation_id=f"legacy::{latest.question_id}",
            created_at=latest.created_at,
            updated_at=latest.created_at,
            profile_scope_id=latest.profile_scope_id,
            material_key=latest.material_key,
            material_id=latest.material_id,
            anchor=latest.anchor,
            message_count=1,
        )

    def _build_legacy_messages(self, conversation_id: str) -> list[ConversationMessage]:
        """把旧问题记录回放成单条用户消息。"""

        legacy_conversation = self._build_legacy_conversation(conversation_id)
        if legacy_conversation is None:
            return []
        question_id = conversation_id.removeprefix("legacy::")
        record = self.get_question(question_id)
        if record is None:
            return []
        return [
            ConversationMessage(
                message_id=f"legacy-message::{record.question_id}",
                conversation_id=conversation_id,
                question_id=record.question_id,
                role="user",
                message_order=1,
                content=record.question_text,
                created_at=record.created_at,
            )
        ]
