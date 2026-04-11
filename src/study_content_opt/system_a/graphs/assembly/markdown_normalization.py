"""学习材料 Markdown 规范化模块。

作用：
    统一清洗 LLM 产出的 Markdown 文本，修复会影响公式渲染与阅读体验的两类问题：
    一是意外混入的不可见控制字符；二是被错误包裹进 fenced code block 的纯公式块。

调用场景：
    assembly 组装阶段在片段与段落落盘前调用；
    webapp 在读取历史产物并构造 viewer DTO 时也会复用这里的规则。
"""

from __future__ import annotations

import re

_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_FENCED_BLOCK_PATTERN = re.compile(
    r"(?P<prefix>(?:^|\n))```(?P<lang>[A-Za-z0-9_-]*)[ \t]*\n(?P<body>.*?)(?<=\n)```(?=\n|$)",
    re.S,
)
_TEX_COMMAND_PATTERN = re.compile(r"\\[A-Za-z]+")
_ALLOWED_MATH_BLOCK_LINE_PATTERN = re.compile(
    r"^[A-Za-z0-9\\{}_^=+\-*/().,|<>\[\]&:;'%\s]+$"
)
_DISPLAY_MATH_FENCE_LANGS = {"", "markdown", "tex", "latex"}


def sanitize_markdown_text(content: str) -> str:
    """清洗 Markdown 中影响公式渲染的异常格式。

    作用：
        先移除非法控制字符，再把“纯公式 fenced block”改写为 MathJax 可识别的展示公式。

    关键输入输出：
        输入为任意 Markdown 正文；
        输出为可继续参与 cite 解析、落盘或前端渲染的规范化 Markdown 文本。

    调用场景：
        assembly 片段进入组合阶段前、最终 section 入 viewer 前都会调用。
    """

    if not content:
        return content
    normalized = _CONTROL_CHAR_PATTERN.sub("", content)
    return _FENCED_BLOCK_PATTERN.sub(_replace_formula_fence, normalized)


def _replace_formula_fence(match: re.Match[str]) -> str:
    """把可确定为纯公式的 fenced block 转换成展示公式。"""

    prefix = match.group("prefix")
    language = match.group("lang").strip().lower()
    body = match.group("body")
    if language not in _DISPLAY_MATH_FENCE_LANGS:
        return match.group(0)
    if not _looks_like_pure_formula_block(body):
        return match.group(0)
    formula_body = body.strip("\n")
    return f"{prefix}\\[\n{formula_body}\n\\]"


def _looks_like_pure_formula_block(body: str) -> bool:
    """判断 fenced block 是否几乎可以肯定是纯公式展示块。

    作用：
        只在判断足够保守时才做自动修复，避免把真实代码示例误改成数学公式。

    关键输入输出：
        输入为 fenced block 内部正文；
        输出为布尔值，表示是否应被视为展示公式。

    调用场景：
        `_replace_formula_fence()` 在执行自动修复前调用。
    """

    stripped_lines = [line.strip() for line in body.strip().splitlines() if line.strip()]
    if not stripped_lines:
        return False
    if not any(_TEX_COMMAND_PATTERN.search(line) for line in stripped_lines):
        return False
    for line in stripped_lines:
        # 出现自然语言、引用标记或新的代码围栏时，不再把该块当作纯公式。
        if "[cite:" in line or "```" in line:
            return False
        if re.search(r"[\u4e00-\u9fff]", line):
            return False
        if not _ALLOWED_MATH_BLOCK_LINE_PATTERN.fullmatch(line):
            return False
    return True
