"""System B 文件存储模块。

作用：
    使用本地 JSON/JSONL 文件保存问题记录、问题分析和当前学习者画像。

调用场景：
    `LearnerProfileService` 在本地开发和第一版原型中通过该存储层读写证据数据。
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from study_content_opt.system_b.models import (
    ConversationDetail,
    ConversationMessage,
    ConversationRecord,
    LearnerProfile,
    QuestionAnalysis,
    QuestionRecord,
)

_ModelT = TypeVar("_ModelT", bound=BaseModel)


class SystemBStorageConflictError(RuntimeError):
    """System B 存储冲突错误。

    作用：
        表示按全局 ID 兼容查询时，在多个课程分片中发现同一记录。

    调用场景：
        仅按 `conversation_id` 查询详情且多分片命中时抛出。
    """


class SystemBFileStorage:
    """System B 本地文件存储。

    作用：
        封装 `artifacts/system_b/` 下的问题、分析和画像文件读写细节。

    核心字段含义：
        `data_dir` 是数据目录；`questions_path` 与 `analyses_path` 是追加写入 JSONL；
        `conversations_path` 与 `conversation_messages_path` 记录显式会话；
        `profiles_path` 是按课程分类画像作用域索引的当前画像 JSON。

    调用场景：
        webapp 创建 `LearnerProfileService` 时注入该对象。
    """

    def __init__(
        self,
        data_dir: Path,
        *,
        system_b_path_resolver: Callable[[str], str] | None = None,
    ) -> None:
        """初始化并确保数据目录存在。

        关键输入输出：
            `system_b_path_resolver` 为空时沿用单目录存储；
            非空时按 `profile_scope_id` 解析课程分片子目录。
        """

        self.data_dir = data_dir
        self._system_b_path_resolver = system_b_path_resolver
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
