"""渲染层 Web 应用包。

作用：
    提供 FastAPI 驱动的最小 viewer/BFF 能力，
    负责把 `learning_material.json` 等离线产物转换为前端可直接消费的阅读接口。

调用场景：
    CLI 启动 web 服务、前端开发联调、后续部署渲染层时都会复用这里的模块。
"""

from pathlib import Path

# 这里统一定义仓库根目录，避免各模块各自回推路径导致解析规则不一致。
PROJECT_ROOT = Path(__file__).resolve().parents[3]

