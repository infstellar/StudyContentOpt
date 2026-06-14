"""公开资源 URL 构造模块。

作用：
    把仓库内资源路径转换为 viewer 或外部消费者可访问的 URL，
    避免学习材料正文中持久化本地文件系统路径。

调用场景：
    System A 生成 PPT 插入 Markdown、viewer DTO 输出 slide 图片 URL 时复用。
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote


def build_asset_url(
    path_value: Path | None,
    *,
    project_root: Path,
    public_asset_base_url: str | None = None,
) -> str | None:
    """把本地资源路径转换为可访问 URL。

    作用：
        根据项目根目录把绝对路径转换为仓库相对路径，再拼接 `/api/assets` 路由。
        当配置公开域名前缀时输出绝对 URL；否则输出本地开发可用的相对 URL。

    关键输入输出：
        输入为资源路径、项目根目录和可选公开 URL 前缀；
        输出为 URL 字符串，路径为空时返回 `None`。

    调用场景：
        PPT 插入 agent、viewer slide DTO 和 cite slide 图片 URL 构造时调用。
    """

    if path_value is None:
        return None

    resolved_project_root = project_root.resolve()
    if path_value.is_absolute():
        resolved_path = path_value.resolve()
        try:
            relative_path = resolved_path.relative_to(resolved_project_root)
        except ValueError as error:
            raise ValueError("Asset path must stay within the project root.") from error
    else:
        relative_path = path_value

    asset_route = f"/api/assets?path={quote(relative_path.as_posix(), safe='/')}"
    normalized_base_url = (public_asset_base_url or "").strip().rstrip("/")
    if not normalized_base_url:
        return asset_route
    return f"{normalized_base_url}{asset_route}"
