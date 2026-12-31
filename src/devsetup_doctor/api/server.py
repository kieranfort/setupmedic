from __future__ import annotations

import secrets
import socket
import sys
import threading
import time
import webbrowser
from collections.abc import Callable

import uvicorn

from devsetup_doctor.api.app import create_app
from devsetup_doctor.service import DoctorService

HOST = "127.0.0.1"


class PortUnavailable(Exception):
    pass


def _bind(port: int) -> socket.socket:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform == "win32":
        # Here SO_REUSEADDR would let another program take over the port.
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        # Lets a restart use the port while old connections finish closing.
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        listener.bind((HOST, port))
    except OSError as exc:
        listener.close()
        raise PortUnavailable(f"Port {port} is already in use.") from exc
    return listener


def serve(
    service: DoctorService,
    *,
    port: int = 0,
    open_browser: bool = True,
    on_ready: Callable[[str], None] = lambda url: None,
) -> None:
    """Run the interface until interrupted. Port 0 picks any free port."""
    token = secrets.token_urlsafe(32)
    listener = _bind(port)
    url = f"http://{HOST}:{listener.getsockname()[1]}/auth?token={token}"
    # Access logs would record the launch link, so they stay off.
    config = uvicorn.Config(
        create_app(service, token), log_level="error", access_log=False, server_header=False
    )
    server = uvicorn.Server(config)

    def announce() -> None:
        while not server.started:
            if server.should_exit:
                return
            time.sleep(0.05)
        on_ready(url)
        if open_browser:
            webbrowser.open(url)

    threading.Thread(target=announce, daemon=True).start()
    try:
        server.run(sockets=[listener])
    finally:
        listener.close()
