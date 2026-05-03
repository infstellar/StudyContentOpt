"""System B 文件存储模块。

作用：
    使用本地 JSON/JSONL 文件保存问题记录、问题分析和当前学习者画像。

调用场景：
    `LearnerProfileService` 在本地开发和第一版原型中通过该存储层读写证据数据。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from study_content_opt.system_b.models import (
    LearnerProfile,
    QuestionAnalysis,
    QuestionRecord,
)

_ModelT = TypeVar("_ModelT", bound=BaseModel)


class SystemBFileStorage:
    """System B 本地文件存储。

    作用：
        封装 `artifacts/system_b/` 下的问题、分析和画像文件读写细节。

    核心字段含义：
        `data_dir` 是数据目录；`questions_path` 与 `analyses_path` 是追加写入 JSONL；
        `profiles_path` 是按材料 key 和指纹索引的当前画像 JSON。

    调用场景：
        webapp 创建 `LearnerProfileService` 时注入该对象。
    """

    def __init__(self, data_dir: Path) -> None:
        """初始化并确保数据目录存在。"""

        self.data_dir = data_dir
        self.questions_path = self.data_dir / "questions.jsonl"
        self.analyses_path = self.data_dir / "analyses.jsonl"
        self.profiles_path = self.data_dir / "profiles.json"
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def append_question(self, record: QuestionRecord) -> None:
        """追加保存一条问题记录。"""

        self._append_jsonl(self.questions_path, record)

    def get_question(self, question_id: str) -> QuestionRecord | None:
        """按问题 ID 读取问题记录。"""

        for record in self._read_jsonl(self.questions_path, QuestionRecord):
            if record.question_id == question_id:
                return record
        return None

    def list_questions(
        self,
        *,
        material_key: str,
        material_fingerprint: str,
    ) -> list[QuestionRecord]:
        """按材料 key 与指纹读取问题记录列表。"""

        return [
            record
            for record in self._read_jsonl(self.questions_path, QuestionRecord)
            if record.material_key == material_key
            and record.material_fingerprint == material_fingerprint
        ]

    def append_analysis(self, analysis: QuestionAnalysis) -> None:
        """追加保存一条问题分析记录。"""

        self._append_jsonl(self.analyses_path, analysis)

    def get_analysis_for_question(self, question_id: str) -> QuestionAnalysis | None:
        """读取某个问题最新的一条分析记录。"""

        matched = [
            item
            for item in self._read_jsonl(self.analyses_path, QuestionAnalysis)
            if item.question_id == question_id
        ]
        return matched[-1] if matched else None

    def list_analyses(
        self,
        *,
        material_key: str,
        material_fingerprint: str,
        completed_only: bool = False,
    ) -> list[QuestionAnalysis]:
        """按材料 key 与指纹读取问题分析列表。"""

        analyses = [
            analysis
            for analysis in self._read_jsonl(self.analyses_path, QuestionAnalysis)
            if analysis.material_key == material_key
            and analysis.material_fingerprint == material_fingerprint
        ]
        if completed_only:
            return [analysis for analysis in analyses if analysis.status == "completed"]
        return analyses

    def save_profile(self, profile: LearnerProfile) -> None:
        """保存当前画像，并按材料 key 与指纹覆盖同范围旧画像。"""

        profiles = self._read_profiles()
        profiles[self._profile_key(profile.material_key, profile.material_fingerprint)] = (
            profile.model_dump(mode="json")
        )
        self.profiles_path.write_text(
            json.dumps(profiles, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def get_profile(
        self,
        *,
        material_key: str,
        material_fingerprint: str,
    ) -> LearnerProfile | None:
        """按材料 key 与指纹读取当前画像。"""

        payload = self._read_profiles().get(self._profile_key(material_key, material_fingerprint))
        if payload is None:
            return None
        return LearnerProfile.model_validate(payload)

    def _append_jsonl(self, path: Path, model: BaseModel) -> None:
        """把单个模型追加写入 JSONL 文件。"""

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

    def _read_profiles(self) -> dict[str, object]:
        """读取画像索引文件，文件缺失时返回空索引。"""

        if not self.profiles_path.exists():
            return {}
        return json.loads(self.profiles_path.read_text(encoding="utf-8"))

    def _profile_key(self, material_key: str, material_fingerprint: str) -> str:
        """生成画像隔离键。"""

        return f"{material_key}::{material_fingerprint}"
