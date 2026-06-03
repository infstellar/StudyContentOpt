"""共享材料编辑的 line snapshot 工具模块。

作用：
    将 section 的 Markdown 源文本拆成稳定的物理行快照，并提供内容摘要计算。

调用场景：
    line patch 服务在构建和重建 latest projection 时调用这里的函数。
"""

from __future__ import annotations

from hashlib import sha256

from study_content_opt.material_editing.models import LineSnapshot


def split_lines_preserving_empty(content: str) -> list[str]:
    """按物理行拆分文本并保留空行。

    作用：
        以源 Markdown 的真实换行作为行级编辑边界，而不是依赖视觉换行。

    关键输入输出：
        输入为单个 section 的 Markdown 文本；
        输出为按物理行拆分后的字符串列表，空行会被保留。

    调用场景：
        line snapshot 构建和 patch 应用时都需要稳定的物理行视图。
    """

    if content == "":
        return [""]
    return content.split("\n")


def build_line_snapshots(
    *,
    period_id: str,
    section_id: str,
    content: str,
) -> list[LineSnapshot]:
    """为单个 section 构建 line snapshot 列表。

    作用：
        给 section 的每一行分配稳定的行号和行标识，供 patch 定位与校验。

    关键输入输出：
        输入为 period、section 和 section 文本；
        输出为按顺序排列的 line snapshot 列表。

    调用场景：
        构建 latest projection、重建 projection 和应用 patch 前的校验阶段。
    """

    lines = split_lines_preserving_empty(content)
    return [
        LineSnapshot(
            period_id=period_id,
            section_id=section_id,
            line_id=f"L{line_number:03d}",
            line_number=line_number,
            text=line_text,
        )
        for line_number, line_text in enumerate(lines, start=1)
    ]


def render_lines(lines: list[str]) -> str:
    """把物理行重新渲染为 Markdown 文本。

    作用：
        将 line snapshot 或工作区行列表恢复成单个 section 的 Markdown 字符串。

    关键输入输出：
        输入为按顺序排列的行文本；
        输出为以 `\n` 连接后的 Markdown 文本。

    调用场景：
        patch 批次应用完毕后重建 section 的最新投影内容。
    """

    return "\n".join(lines)


def fingerprint_text(content: str) -> str:
    """计算文本内容指纹。

    作用：
        为 patch match 和 projection cache 提供稳定的内容哈希。

    关键输入输出：
        输入为任意文本；
        输出为 SHA-256 十六进制字符串。

    调用场景：
        patch 校验、projection 重建和缓存命中判断时使用。
    """

    return sha256(content.encode("utf-8")).hexdigest()

