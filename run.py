"""Prepare the local demo environment and start Ollama and the Northwind web app."""

from __future__ import annotations

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parent
OLLAMA_URL = "http://127.0.0.1:11434"
WEB_URL = "http://127.0.0.1:8000"


def read_env_file(path: Path) -> dict[str, str]:
    values = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip().strip("\"'")
    return values


def write_env_value(path: Path, key: str, value: str) -> None:
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    for index, line in enumerate(lines):
        if line.strip().startswith(f"{key}="):
            lines[index] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def prepare_environment_files() -> None:
    web_env = ROOT / ".env"
    if not web_env.exists():
        shutil.copyfile(ROOT / ".env.example", web_env)
        print("Đã tạo .env từ .env.example")

    values = read_env_file(web_env)
    secret = os.environ.get("WEB_SESSION_SECRET", values.get("WEB_SESSION_SECRET", ""))
    if len(secret) < 32 or secret == "replace-this":
        secret = secrets.token_urlsafe(48)
        write_env_value(web_env, "WEB_SESSION_SECRET", secret)
        print("Đã tạo WEB_SESSION_SECRET ngẫu nhiên trong .env")
        os.environ.pop("WEB_SESSION_SECRET", None)

    agent_env = ROOT / "agent" / ".env"
    if not agent_env.exists():
        shutil.copyfile(ROOT / "agent" / ".env.example", agent_env)
        print("Đã tạo agent/.env từ agent/.env.example")


def python_in_venv() -> Path:
    if os.name == "nt":
        return ROOT / ".venv" / "Scripts" / "python.exe"
    return ROOT / ".venv" / "bin" / "python"


def prepare_python_environment() -> Path:
    if sys.version_info < (3, 10):
        raise RuntimeError("Cần Python 3.10 trở lên.")

    python = python_in_venv()
    if not python.exists():
        print("Đang tạo môi trường .venv...")
        subprocess.run([sys.executable, "-m", "venv", str(ROOT / ".venv")], check=True)

    print("Đang cài/kiểm tra thư viện Python...")
    subprocess.run(
        [str(python), "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")],
        cwd=ROOT,
        check=True,
    )
    return python


def http_ready(url: str, timeout: float = 2) -> bool:
    try:
        with urlopen(url, timeout=timeout):
            return True
    except (OSError, URLError, TimeoutError):
        return False


def spawn_background(command: list[str], cwd: Path) -> subprocess.Popen:
    if os.name == "nt":
        return subprocess.Popen(
            command,
            cwd=cwd,
            creationflags=subprocess.CREATE_NEW_CONSOLE
            | subprocess.CREATE_NEW_PROCESS_GROUP,
        )
    return subprocess.Popen(
        command,
        cwd=cwd,
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )


def wait_for_url(url: str, process: subprocess.Popen, seconds: int = 30) -> bool:
    for _ in range(seconds * 2):
        if http_ready(url):
            return True
        if process.poll() is not None:
            return False
        time.sleep(0.5)
    return False


def start_ollama() -> tuple[bool, str]:
    if http_ready(f"{OLLAMA_URL}/api/tags"):
        return True, "Ollama đã chạy."

    executable = shutil.which("ollama")
    if not executable:
        return False, "Không tìm thấy lệnh ollama; cần cài Ollama trước."

    try:
        process = spawn_background([executable, "serve"], ROOT)
    except OSError as error:
        return False, f"Không thể chạy Ollama: {error}"
    if wait_for_url(f"{OLLAMA_URL}/api/tags", process):
        return True, "Đã khởi động Ollama."
    return False, "Không thể khởi động Ollama; kiểm tra cửa sổ/log Ollama."


def configured_model() -> str:
    return os.environ.get(
        "AI_LOCAL_MODEL",
        read_env_file(ROOT / "agent" / ".env").get("AI_LOCAL_MODEL", "qwen2.5:3b"),
    )


def ollama_has_model(model: str) -> bool:
    try:
        with urlopen(f"{OLLAMA_URL}/api/tags", timeout=3) as response:
            models = json.load(response).get("models", [])
        return any(item.get("name") == model or item.get("model") == model for item in models)
    except (OSError, URLError, TimeoutError, json.JSONDecodeError):
        return False


def database_check(python: Path) -> tuple[bool, str]:
    check = """\
from web.app.main import (
    database, validate_auth_config, validate_business_schema, validate_account_schema
)
validate_auth_config()
with database() as connection:
    validate_business_schema(connection.sqlalchemy_connection)
    validate_account_schema(connection)
"""
    result = subprocess.run(
        [str(python), "-c", check],
        cwd=ROOT,
        text=True,
        capture_output=True,
        env=os.environ.copy(),
    )
    if result.returncode == 0:
        return True, "Database và schema website đã sẵn sàng."
    detail = (result.stderr or result.stdout).strip().splitlines()
    return False, detail[-1] if detail else "Không kết nối hoặc kiểm tra được database."


def start_website(python: Path) -> tuple[bool, str]:
    if http_ready(f"{WEB_URL}/"):
        return True, "Website đã chạy tại " + WEB_URL

    with socket.socket() as listener:
        try:
            listener.bind(("127.0.0.1", 8000))
        except OSError:
            return False, "Cổng 8000 đang được tiến trình khác sử dụng."

    try:
        process = spawn_background(
            [
                str(python),
                "-m",
                "uvicorn",
                "web.app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
            ],
            ROOT,
        )
    except OSError as error:
        return False, f"Không thể khởi động website: {error}"
    if wait_for_url(f"{WEB_URL}/", process, seconds=30):
        return True, "Đã khởi động website tại " + WEB_URL
    return False, "Website chưa khởi động được; kiểm tra cửa sổ Uvicorn và cấu hình."


def main() -> int:
    print("=== Khởi tạo demo Northwind ===")
    try:
        prepare_environment_files()
        python = prepare_python_environment()
    except (OSError, subprocess.CalledProcessError, RuntimeError) as error:
        print(f"\nKhởi tạo thất bại: {error}")
        return 1

    ollama_ok, ollama_message = start_ollama()
    print(f"{'OK' if ollama_ok else 'CHƯA XONG'} Ollama: {ollama_message}")

    model = configured_model()
    model_ok = ollama_ok and ollama_has_model(model)
    if model_ok:
        print(f"OK Model Ollama đã sẵn sàng: {model}")
    else:
        print(f"CHƯA XONG Model Ollama chưa được tải: {model}")

    database_ok, database_message = database_check(python)
    print(f"{'OK' if database_ok else 'CHƯA XONG'} Database: {database_message}")

    website_ok = False
    if database_ok:
        website_ok, website_message = start_website(python)
        print(f"{'OK' if website_ok else 'CHƯA XONG'} Website: {website_message}")
    else:
        print("CHƯA CHẠY Website vì database chưa sẵn sàng.")

    print("\nThiết lập các thành phần tự động đã hoàn tất.")
    print("=== Các bước còn lại để chạy demo ===")
    remaining_steps = []
    if not ollama_ok:
        remaining_steps.append(
            "Cài Ollama for Windows, mở PowerShell mới rồi chạy lại: python run.py"
        )
    elif not model_ok:
        remaining_steps.append(f"Tải model bằng lệnh: ollama pull {model}")
    if not database_ok:
        remaining_steps.extend(
            [
                "Mở SQL Server/SSMS và chạy database/QLBH-northwindDatabase.sql.",
                "Chọn database QLBH_ThucHanh rồi chạy database/Account.sql.",
                "Cấp quyền database cho Windows account chạy website theo README.md.",
                "Kiểm tra DATABASE_URL trong .env, sau đó chạy lại: python run.py",
            ]
        )
    elif website_ok:
        remaining_steps.append(
            f"Mở {WEB_URL} và đăng nhập bằng tài khoản đã tạo trong database."
        )
    if website_ok and not model_ok:
        remaining_steps.append(
            "Website chạy được; Support local chỉ hoạt động sau khi Ollama có model."
        )
    if website_ok and model_ok:
        remaining_steps.append(
            "Website và Support local đã sẵn sàng. Cloud AI là tùy chọn, mặc định tắt."
        )
    for step_number, step in enumerate(remaining_steps, start=1):
        print(f"{step_number}. {step}")
    print("\nrun.py không chạy hoặc thay đổi bất kỳ file SQL/database nào.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
