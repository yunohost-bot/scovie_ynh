"""Regression tests for the proxy and Gunicorn settings shipped in the package."""

import os
import runpy
import socket
import subprocess
import sys
import time
from http.client import HTTPResponse
from pathlib import Path

import pytest
from gunicorn.config import Config
from gunicorn.http.message import Request
from gunicorn.http.unreader import IterUnreader

CONF = Path(__file__).resolve().parents[1] / "conf"


def test_restore_with_reused_pid(tmp_path):
    """The PID from a backup may belong to a different process after restore."""
    pid_file = tmp_path / "gunicorn.pid"
    reused_pid = str(os.getpid())
    pid_file.write_text(reused_pid + "\n", encoding="ascii")
    config = (CONF / "gunicorn.conf.py").read_text(encoding="utf-8")
    config = config.replace("__INSTALL_DIR__", str(tmp_path)).replace("__PORT__", "8000")
    (tmp_path / "gunicorn.conf.py").write_text(config, encoding="utf-8")
    (tmp_path / "wsgi.py").write_text(
        "def application(environ, start_response):\n"
        "    start_response('200 OK', [('Content-Type', 'text/plain')])\n"
        "    return [b'restored']\n",
        encoding="utf-8",
    )
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "gunicorn",
            "--config",
            "gunicorn.conf.py",
            "--bind",
            "unix:app.sock",
            "--workers",
            "1",
            "--access-logfile",
            "-",
            "--error-logfile",
            "-",
            "wsgi:application",
        ],
        cwd=tmp_path,
    )
    try:
        for _ in range(250):
            if (tmp_path / "app.sock").exists() or server.poll() is not None:
                break
            time.sleep(0.02)

        assert server.poll() is None
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(4)
            client.connect(str(tmp_path / "app.sock"))
            client.sendall(b"GET / HTTP/1.0\r\nHost: domain.tld\r\n\r\n")
            response = HTTPResponse(client)
            response.begin()
            assert response.status == 200
            assert response.read() == b"restored"
    finally:
        server.terminate()
        server.wait(timeout=5)
    assert pid_file.read_text(encoding="ascii").strip() == reused_pid


def test_yunohost_https_request():
    # The proxy uses X-Forwarded-Proto for HTTPS. Older Gunicorn defaults
    # interpreted an additional X-Forwarded-Protocol value differently.
    config = runpy.run_path(str(CONF / "gunicorn.conf.py"))
    settings = Config()
    settings.set("secure_scheme_headers", config["secure_scheme_headers"])
    headers = (
        b"GET /admin/ HTTP/1.1\r\n"
        b"Host: domain.tld\r\n"
        b"X-Forwarded-Proto: https\r\n"
        b"X-Forwarded-Protocol: https\r\n\r\n"
    )
    request = Request(settings, IterUnreader([headers]), ("127.0.0.1", 8000))
    assert request.scheme == "https"


@pytest.mark.parametrize("prefix", ["", "/ecole"])
def test_media_routing(tmp_path, prefix):
    """Serve an existing image from MEDIA_ROOT, independently of Django."""
    image = tmp_path / "public/media/static/uploads/sample.png"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"uploaded file")
    template = (CONF / "nginx.conf").read_text(encoding="utf-8")
    config = (
        template.replace("__PATH__", prefix)
        .replace("__INSTALL_DIR__", str(tmp_path))
        .replace("__PORT__", "8000")
    )

    # Only the upload location is exercised here. SSO needs a real YunoHost.
    (tmp_path / "proxy_params_with_auth").touch()
    (tmp_path / "nginx.conf").write_text(
        "daemon off; master_process off; pid nginx.pid; error_log stderr; events {} "
        "http { access_log off; client_body_temp_path body; proxy_temp_path proxy; "
        "fastcgi_temp_path fastcgi; uwsgi_temp_path uwsgi; scgi_temp_path scgi; "
        "server { listen unix:media.sock; " + config + " } }",
        encoding="utf-8",
    )
    server = subprocess.Popen(
        ["nginx", "-p", str(tmp_path), "-c", "nginx.conf", "-e", "stderr"],
        cwd=tmp_path,
    )
    try:
        for _ in range(100):
            if (tmp_path / "media.sock").exists() or server.poll() is not None:
                break
            time.sleep(0.02)

        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(4)
            client.connect(str(tmp_path / "media.sock"))
            url = f"{prefix}/media/static/uploads/sample.png"
            client.sendall(f"GET {url} HTTP/1.0\r\nHost: domain.tld\r\n\r\n".encode())
            response = HTTPResponse(client)
            response.begin()
            assert response.status == 200
            assert response.read() == image.read_bytes()
    finally:
        server.terminate()
        server.wait(timeout=5)
