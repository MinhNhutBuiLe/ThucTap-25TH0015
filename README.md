# Northwind ERP & Supply Chain

Website quản lý dữ liệu Northwind được đặt trong `web/`; mã tích hợp AI cũ được tách riêng trong `agent/` và không được website import hay cung cấp API. Website có đăng nhập với hai vai trò `quanly` và `nhanvien`.

## Yêu cầu

- Python 3.10+
- SQL Server Express với instance `SQLEXPRESS`
- Microsoft ODBC Driver 18 for SQL Server

## Cài đặt và cấu hình

Tạo database mẫu bằng SSMS bằng cách chạy `database/QLBH-northwindDatabase.sql`. Script tạo lại các bảng nghiệp vụ nên chỉ chạy trên database mới hoặc khi có thể xóa dữ liệu hiện có.

Nếu chưa có SQL Login cho website, tạo login và user database bằng SSMS (thay mật khẩu mẫu):

```sql
USE [master];
CREATE LOGIN [qlbh_app] WITH PASSWORD = 'ThayBangMatKhauSQLManh!';
GO
USE [QLBH_ThucHanh];
CREATE USER [qlbh_app] FOR LOGIN [qlbh_app];
GRANT CONNECT TO [qlbh_app];
GRANT SELECT, INSERT, UPDATE, DELETE ON SCHEMA::dbo TO [qlbh_app];
GO
```

Tạo môi trường và file cấu hình trong thư mục gốc repo:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Sửa `.env` với địa chỉ SQL Server, mật khẩu mạnh cho từng vai trò và một khóa phiên ngẫu nhiên dài tối thiểu 32 ký tự. Ví dụ tạo khóa trên PowerShell:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

`WEB_MANAGER_USERNAME` mặc định là `quanly`; `WEB_STAFF_USERNAME` mặc định là `nhanvien`. Mỗi mật khẩu website phải có ít nhất 12 ký tự. Không dùng chung mật khẩu SQL Server và website, không commit `.env`. Với truy cập qua HTTPS, đặt `WEB_COOKIE_SECURE=true`; khi phát triển trên localhost HTTP, để `false`.

Ví dụ `DATABASE_URL` với SQLExpress:

```text
mssql+pyodbc://qlbh_app:<mat-khau-url-encode>@localhost\SQLEXPRESS/QLBH_ThucHanh?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes
```

SQL Login chỉ dùng để kết nối database, không phải tài khoản đăng nhập website. Ứng dụng không tự tạo hoặc thay đổi schema Northwind; login SQL runtime chỉ cần quyền `SELECT`, `INSERT`, `UPDATE`, `DELETE` trên schema `dbo`.

## Chạy website

```powershell
uvicorn web.app.main:app --reload
```

Mở `http://127.0.0.1:8000`. Tất cả API nghiệp vụ yêu cầu đăng nhập. `quanly` được thêm/sửa/xóa dữ liệu và tạo đơn hàng; `nhanvien` có quyền xem và tạo đơn hàng nhưng không được tạo, sửa hoặc xóa dữ liệu nghiệp vụ. Backend kiểm tra quyền cho từng yêu cầu, không chỉ ẩn nút trên giao diện.

## Thư mục `agent`

`agent/assistant.py` lưu dịch vụ trợ lý Northwind cũ dưới dạng mô-đun độc lập; website hiện tại không import hoặc đăng ký các endpoint AI. Cấu hình AI mẫu và dependency riêng nằm trong `agent/`. Không cần cài Ollama, model AI hay dependency AI để chạy website.

## Kiểm tra

```powershell
python -m pytest
```

Các bài kiểm tra dùng SQLite tạm cho dữ liệu nghiệp vụ; chạy website thật cần SQL Server và ODBC Driver.
