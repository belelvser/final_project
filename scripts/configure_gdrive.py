"""Сохранить OAuth-клиент Google Desktop только в игнорируемом config.local."""
import argparse
import json
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client_json", type=Path)
    args = parser.parse_args()
    client = json.loads(args.client_json.read_text(encoding="utf-8-sig")).get("installed")
    if not client or not client.get("client_id") or not client.get("client_secret"):
        raise ValueError("Нужен JSON OAuth-клиента типа Desktop app")
    root = Path(__file__).resolve().parents[1]
    for key in ("client_id", "client_secret"):
        subprocess.run([sys.executable, "-m", "dvc", "remote", "modify", "--local", "gdrive",
                        f"gdrive_{key}", client[key]], cwd=root, check=True, capture_output=True)
    print("OAuth-клиент записан в .dvc/config.local. Теперь выполните dvc push и авторизацию Google.")


if __name__ == "__main__":
    main()
