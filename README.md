# Northwind ERP & Supply Chain Demo

Demo quản trị phân phối và chuỗi cung ứng Northwind dùng Python, FastAPI, SQLAlchemy và Microsoft SQL Server. Dashboard tổng hợp doanh thu, đơn chưa giao, khách hàng có đơn và cảnh báo tồn kho; các phân hệ gồm Products & Inventory, Orders & Logistics, CRM, Employees & Territories và Sales Analytics. Có thể duyệt, thêm, sửa và xóa dữ liệu nghiệp vụ.

Ứng dụng tải thẳng vào demo, không có đăng nhập, tài khoản ứng dụng hay phân quyền vai trò. Tìm kiếm toàn hệ thống, bộ lọc kho, chi tiết đơn/khách hàng, chuyển đổi hiển thị USD/EUR/VND và giao diện tối là các tiện ích phía UI. Quy đổi tiền dùng tỷ giá minh họa cố định; số liệu Northwind gốc vẫn là USD. Dữ liệu là mẫu lịch sử, không dùng cho vận hành thực tế. Chỉ chạy trên máy cục bộ hoặc mạng tin cậy; không đưa demo không xác thực lên Internet.

SQL Server vẫn xác thực kết nối database bằng SQL Login trong `DATABASE_URL`. Tài khoản SQL này không phải tài khoản đăng nhập vào website.

## Yêu cầu

- Windows 10/11, Python 3.10+ và Git.
- SQL Server Express với instance `SQLEXPRESS`.
- Microsoft ODBC Driver 18 for SQL Server.
- SSMS để nạp database và cấu hình SQL Login.
- Ollama và model `qwen2.5:3b` nếu dùng Local AI.

## 1. Tạo database demo mới

Mở SSMS, kết nối tới `.\SQLEXPRESS` bằng Windows Authentication, rồi chạy `database/QLBH-northwindDatabase.sql`. Script tạo `QLBH_ThucHanh`, các bảng nghiệp vụ và dữ liệu Northwind mẫu. Chạy trên database mới: script xóa/tạo lại các bảng nghiệp vụ, vì vậy không chạy trên database đang có dữ liệu cần giữ.

Script không tạo bảng `users` hoặc `sessions`; app không còn dùng các bảng đó. Nếu tái sử dụng database cũ và muốn xóa hai bảng đăng nhập cũ:

```sql
USE [QLBH_ThucHanh];
DROP TABLE IF EXISTS dbo.sessions;
DROP TABLE IF EXISTS dbo.users;
```

## 2. Tạo SQL Login cho ứng dụng

Chạy lệnh sau trong SSMS bằng tài khoản quản trị SQL Server. Đổi mật khẩu mẫu. SQL Server cần bật SQL Server Authentication (Mixed Mode); khởi động lại dịch vụ SQLExpress nếu vừa đổi chế độ.

```sql
USE [master];
CREATE LOGIN [qlbh_app] WITH PASSWORD = 'ThayBangMatKhauManh!';
GO

USE [QLBH_ThucHanh];
CREATE USER [qlbh_app] FOR LOGIN [qlbh_app];
GRANT CONNECT TO [qlbh_app];
GRANT SELECT, INSERT, UPDATE, DELETE ON SCHEMA::dbo TO [qlbh_app];
GO
```

Ứng dụng chỉ đọc và thay đổi dữ liệu trong các bảng đã có, không tự tạo bảng quản trị hay thay đổi schema. Không cần cấp `db_owner`, `CREATE TABLE`, `ALTER` hoặc `REFERENCES` cho login runtime. Nếu login hoặc database user đã tồn tại, không chạy lại các lệnh `CREATE`; kiểm tra login được enable và database user được ánh xạ đúng login.

## 3. Tạo môi trường Python và cấu hình

Trong PowerShell, tại thư mục repo:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Nếu PowerShell chặn kích hoạt venv, có thể chạy trực tiếp bằng `.\.venv\Scripts\python.exe` và `.\.venv\Scripts\uvicorn.exe`.

Sửa `DATABASE_URL` trong `.env` với máy chủ, login và mật khẩu SQL Server:

```text
DATABASE_URL=mssql+pyodbc://qlbh_app:<mat-khau-url-encode>@localhost/QLBH_ThucHanh?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes
```

Với SQLExpress trên máy hiện tại, dùng `localhost\SQLEXPRESS` thay cho `localhost`:

```text
DATABASE_URL=mssql+pyodbc://qlbh_app:<mat-khau-url-encode>@localhost\SQLEXPRESS/QLBH_ThucHanh?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes
```

Giữ dấu `\` nguyên dạng, không đổi thành `%5C`. Nếu mật khẩu có ký tự đặc biệt như `@`, `:`, `/`, `?`, `#`, `%`, hãy URL-encode mật khẩu. Không chia sẻ hoặc commit `.env`; file này được gitignore.

## 4. Khởi chạy

Đảm bảo dịch vụ SQL Server (SQLEXPRESS) đang chạy. Nếu dùng Ollama, chạy `ollama pull qwen2.5:3b` một lần và bật Ollama.

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload
```

Mở `http://127.0.0.1:8000`. Trang demo tải trực tiếp; không cần tạo tài khoản. Nếu kết nối SQL lỗi, xem traceback ở cửa sổ Uvicorn và kiểm tra server/instance, Mixed Mode, SQL Login, tên database và ODBC Driver 18.

## AI tùy chọn

Local AI mặc định dùng Ollama tại `http://127.0.0.1:11434/v1` với model `qwen2.5:3b`. Trợ lý được hướng dẫn về schema Northwind: `Customers`, `Products`, `Categories`, `Orders` và `Order Details`; tiền tệ là USD, và dữ liệu đơn hàng phần lớn là lịch sử. Có thể hỏi theo ví dụ “Tìm sản phẩm Chai”, “Tìm sản phẩm trong danh mục Beverages”, “Tìm đơn hàng của Alfreds Futterkiste” hoặc “Tóm tắt doanh thu”. Gemini chưa bật vì `AI_CLOUD_API_KEY` được để trống trong `.env.example`. Khi chủ động cấu hình Gemini, app chỉ gửi các yêu cầu phân tích mẫu và số liệu tổng hợp.

## Kiểm tra

```powershell
python -m pytest
```

Tests dùng SQLite tạm để kiểm tra logic ứng dụng; chạy demo thực tế cần SQL Server Express và ODBC Driver 18.
