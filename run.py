"""Start Nexa on this computer: python run.py"""

import uvicorn

from app.settings import get_settings

if __name__ == "__main__":
    settings = get_settings()
    print("\n  Nexa: http://localhost:8000")
    print("  Painel / panel: http://localhost:8000/panel")
    token_file = settings.data_dir / "admin_token.txt"
    print(f"  Senha / password: {token_file if token_file.exists() else 'ADMIN_TOKEN (.env)'}\n")
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, access_log=False)
