from __future__ import annotations

import argparse
import getpass
import re
import sys

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from web.app.main import ENGINE, hash_password


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Tạo tài khoản website Northwind (mật khẩu được hỏi an toàn)."
    )
    parser.add_argument("--role", choices=("quanly", "nhanvien"), required=True)
    parser.add_argument("--username", required=True)
    args = parser.parse_args()

    username = args.username.strip().lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,100}", username):
        parser.error("Tên đăng nhập phải dài 3-100 ký tự: chữ thường, số, dấu chấm, gạch ngang hoặc gạch dưới.")

    password = getpass.getpass("Mật khẩu (ít nhất 12 ký tự): ")
    confirmation = getpass.getpass("Nhập lại mật khẩu: ")
    if len(password) < 12:
        parser.error("Mật khẩu phải có ít nhất 12 ký tự.")
    if password != confirmation:
        parser.error("Hai mật khẩu không khớp.")

    salt, password_hash = hash_password(password)
    try:
        with ENGINE.begin() as connection:
            role_id = connection.execute(
                text("SELECT RoleId FROM dbo.AppRoles WHERE RoleCode = :role"),
                {"role": args.role},
            ).scalar_one_or_none()
            if role_id is None:
                raise RuntimeError("Không tìm thấy role. Hãy chạy database/Account.sql trước.")
            connection.execute(
                text(
                    """INSERT INTO dbo.AppUsers
                       (Username, PasswordSalt, PasswordHash, RoleId)
                       VALUES (:username, :salt, :password_hash, :role_id)"""
                ),
                {
                    "username": username,
                    "salt": salt,
                    "password_hash": password_hash,
                    "role_id": role_id,
                },
            )
    except IntegrityError:
        print(f"Tài khoản '{username}' đã tồn tại.", file=sys.stderr)
        return 1

    print(f"Đã tạo tài khoản '{username}' với role '{args.role}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
