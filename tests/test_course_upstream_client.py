"""课程上游 HTTP 客户端测试模块。

作用：
    验证服务端 URL allowlist、相对 URL 解析、重定向拒绝和文件下载行为。

调用场景：
    修改课程上游网络配置或 SSRF 边界时运行。
"""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from study_content_opt.course_content import HttpCourseUpstreamClient, UpstreamCourseError


class _RedirectHandler(BaseHTTPRequestHandler):
    """把文件请求重定向到测试指定的第二个 origin。"""

    target_url = ""

    def do_GET(self) -> None:
        """返回跨 origin 重定向，不发送业务响应体。"""

        self.send_response(302)
        self.send_header("Location", self.target_url)
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        """关闭测试服务器默认访问日志。"""


class _TargetHandler(BaseHTTPRequestHandler):
    """记录是否真正访问了未允许的重定向目标。"""

    request_count = 0

    def do_GET(self) -> None:
        """记录请求并返回不应被读取的内容。"""

        type(self).request_count += 1
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"secret")

    def log_message(self, format: str, *args: object) -> None:
        """关闭测试服务器默认访问日志。"""


def _start_server(
    handler: type[BaseHTTPRequestHandler],
) -> tuple[ThreadingHTTPServer, threading.Thread]:
    """启动绑定随机本地端口的测试 HTTP 服务。"""

    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def test_upstream_client_resolves_relative_and_allowed_absolute_urls() -> None:
    """文件 URL 必须按服务端 base URL 解析并限制到允许 origin。"""

    client = HttpCourseUpstreamClient(
        base_url="http://upstream.example:8080",
        connect_timeout_seconds=1,
        read_timeout_seconds=2,
        file_retry_count=0,
        allowed_origins=[],
    )

    assert client.resolve_download_url("/files/1.pdf") == (
        "http://upstream.example:8080/files/1.pdf"
    )
    assert (
        client.resolve_download_url("http://upstream.example:8080/files/2.pdf")
        == "http://upstream.example:8080/files/2.pdf"
    )
    with pytest.raises(UpstreamCourseError, match="origin"):
        client.resolve_download_url("http://internal.example/secret")


def test_cross_origin_redirect_is_rejected_before_target_body_is_requested(
    tmp_path: Path,
) -> None:
    """未允许重定向目标必须在发起目标请求前失败。"""

    _TargetHandler.request_count = 0
    target_server, target_thread = _start_server(_TargetHandler)
    redirect_server, redirect_thread = _start_server(_RedirectHandler)
    _RedirectHandler.target_url = f"http://127.0.0.1:{target_server.server_port}/private"
    base_url = f"http://127.0.0.1:{redirect_server.server_port}"
    client = HttpCourseUpstreamClient(
        base_url=base_url,
        connect_timeout_seconds=1,
        read_timeout_seconds=2,
        file_retry_count=0,
        allowed_origins=[],
    )
    try:
        with pytest.raises(UpstreamCourseError, match="origin"):
            client.download_file("/redirect", tmp_path / "download.bin")
    finally:
        redirect_server.shutdown()
        target_server.shutdown()
        redirect_thread.join(timeout=5)
        target_thread.join(timeout=5)

    assert _TargetHandler.request_count == 0
    assert not (tmp_path / "download.bin").exists()
