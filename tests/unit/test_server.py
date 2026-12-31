from __future__ import annotations

import socket

import pytest

from devsetup_doctor.api.server import HOST, PortUnavailable, _bind


def test_a_port_in_use_is_refused() -> None:
    with _bind(0) as first:
        first.listen()
        with pytest.raises(PortUnavailable):
            _bind(first.getsockname()[1])


def test_the_port_can_be_reused_straight_after_stopping() -> None:
    with _bind(0) as listener:
        listener.listen()
        port = listener.getsockname()[1]
        with socket.create_connection((HOST, port)) as client:
            server_side, _ = listener.accept()
            # The side that closes first is the one that holds the port.
            server_side.close()
            client.recv(1)
    _bind(port).close()
