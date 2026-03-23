"""课程级缓存作用域模块。

作用：
    基于一门课程的输入文件名生成稳定缓存键，并管理课程级缓存目录与清单文件。

调用场景：
    CLI 在启动一轮 pipeline 时生成课程缓存键；
    slide_processing 节点在写入 understanding/alignment 缓存前调用这里解析课程目录。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

COURSE_CACHE_ROOT_DIRNAME = "courses"
COURSE_CACHE_MANIFEST_FILENAME = "manifest.json"


def build_course_cache_manifest(
    *,
    transcript_path: Path,
    slide_path: Path | None,
    course_cache_key: str | None = None,
) -> dict[str, str | None]:
    """构造课程级缓存清单。

    作用：
        只保留输入文件名这一层身份信息，作为课程缓存目录的可读元数据。

    关键输入输出：
        输入为 transcript/slides 路径，输出为适合落盘到 `manifest.json` 的稳定字典。

    调用场景：
        课程级缓存目录首次创建或重复使用时，用于写入/刷新目录清单。
    """

    return {
        "course_cache_key": course_cache_key,
        "cache_scope": "input_filenames",
        "transcript_name": transcript_path.name,
        "slide_name": slide_path.name if slide_path else None,
    }


def build_course_cache_key(*, transcript_path: Path, slide_path: Path | None) -> str:
    """根据课程输入文件名生成稳定缓存键。

    作用：
        把 transcript/slides 的文件名组合成可复现的课程级缓存身份，避免不同课程共用同一目录。

    关键输入输出：
        输入为课程输入文件路径，输出为基于文件名清单计算得到的 SHA1 十六进制字符串。

    调用场景：
        CLI 在构建图状态前调用，为整轮运行注入统一的课程缓存命名空间。
    """

    manifest = build_course_cache_manifest(
        transcript_path=transcript_path,
        slide_path=slide_path,
    )
    serialized = json.dumps(
        manifest,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha1(serialized.encode("utf-8")).hexdigest()


def resolve_course_cache_root(*, cache_dir: Path, course_cache_key: str | None) -> Path:
    """解析课程级缓存根目录。

    作用：
        当存在课程缓存键时，将 slide 相关缓存定位到课程命名空间；否则回退到历史根目录。

    关键输入输出：
        输入为全局缓存根目录与可选课程缓存键，输出为实际应使用的缓存根目录路径。

    调用场景：
        slide_processing 节点在准备 understanding/alignment 子目录前调用。
    """

    if not course_cache_key:
        return cache_dir
    return cache_dir / COURSE_CACHE_ROOT_DIRNAME / course_cache_key


def ensure_course_cache_root(
    *,
    cache_dir: Path,
    course_cache_key: str | None,
    transcript_path: Path | None = None,
    slide_path: Path | None = None,
) -> Path:
    """确保课程级缓存根目录与清单文件存在。

    作用：
        为课程级 slide 缓存准备独立目录，并在目录中写入可读的输入文件名清单。

    关键输入输出：
        输入为缓存根目录、课程缓存键和可选输入路径，输出为可直接继续创建子目录的课程缓存根目录。

    调用场景：
        understanding/alignment 节点在真正写缓存文件之前调用。
    """

    cache_root = resolve_course_cache_root(
        cache_dir=cache_dir,
        course_cache_key=course_cache_key,
    )
    cache_root.mkdir(parents=True, exist_ok=True)
    if not course_cache_key or transcript_path is None:
        return cache_root

    manifest_path = cache_root / COURSE_CACHE_MANIFEST_FILENAME
    manifest_payload = build_course_cache_manifest(
        transcript_path=transcript_path,
        slide_path=slide_path,
        course_cache_key=course_cache_key,
    )
    manifest_path.write_text(
        json.dumps(manifest_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return cache_root
