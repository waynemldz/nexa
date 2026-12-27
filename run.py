"""Start Nexa on this computer: python run.py"""

import socket

import uvicorn

from app.settings import get_settings

PORT = 8000


def local_sockets() -> list[socket.socket]:
    """Listen on both local addresses.

    "localhost" can mean ::1 or 127.0.0.1. When only one answers, Windows may wait seconds on the other first.
    """
    sockets = [socket.create_server(("127.0.0.1", PORT))]
    try:
        sockets.append(socket.create_server(("::1", PORT), family=socket.AF_INET6))
    except OSError:
        pass  # No IPv6 on this computer.
    return sockets


if __name__ == "__main__":
    settings = get_settings()
    try:
        sockets = local_sockets()
    except OSError:
        raise SystemExit(f"A porta {PORT} já está em uso / Port {PORT} is already in use.") from None
    print(f"\n  Nexa: http://localhost:{PORT}")
    if settings.panel_on:
        print(f"  Painel / panel: http://localhost:{PORT}/panel")
        token_file = settings.data_dir / "admin_token.txt"
        print(f"  Senha / password: {token_file if token_file.exists() else 'ADMIN_TOKEN (.env)'}\n")
    server = uvicorn.Server(uvicorn.Config("app.main:app", access_log=False))
    server.run(sockets=sockets)
