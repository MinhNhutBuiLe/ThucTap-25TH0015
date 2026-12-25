# Northwind ERP & Supply Chain

Ứng dụng web quản lý bộ dữ liệu mẫu Northwind: sản phẩm và tồn kho, khách hàng, đơn hàng, nhân viên, báo cáo bán hàng và trợ lý AI. Giao diện được phục vụ từ `web/app/static/`, API viết bằng FastAPI, dữ liệu lưu trong SQL Server.

## Yêu cầu

- Python 3.10 trở lên
- SQL Server (mặc định SQL Server Express, instance `SQLEXPRESS`)
- Microsoft ODBC Driver 18 for SQL Server
- Ollama nếu muốn dùng trợ lý AI local

## 1. Tạo cơ sở dữ liệu

Trong SQL Server Management Studio (SSMS), kết nối tới SQL Server và chạy lần lượt:

1. `database/QLBH-northwindDatabase.sql` để tạo database và dữ liệu nghiệp vụ Northwind.
2. `database/Account.sql` để tạo bảng tài khoản, role, quyền và hai tài khoản demo.

**Lưu ý:** script Northwind tạo lại các bảng nghiệp vụ. Chỉ chạy trên database mới hoặc khi có thể xóa dữ liệu hiện có. Tài khoản demo `quanly` / `nhanvien` dùng mật khẩu `123456`; chỉ dùng thử trên máy cục bộ, không triển khai công khai.

Website kết nối database bằng Windows Authentication. Trong SSMS, dùng đúng Windows account chạy ứng dụng và cấp quyền cho account đó trong database `QLBH_ThucHanh`:

```sql
USE [QLBH_ThucHanh];
DECLARE @login sysname = SUSER_SNAME();
DECLARE @login_sid varbinary(85) = SUSER_SID(@login);

IF @login_sid IS NULL
    THROW 50001, 'Windows login hiện tại chưa được đăng ký trong SQL Server.', 1;

DECLARE @database_user sysname;
SELECT @database_user = name
FROM sys.database_principals
WHERE sid = @login_sid
  AND type IN ('S', 'U', 'G');

IF @database_user IS NULL
BEGIN
    IF DATABASE_PRINCIPAL_ID(@login) IS NOT NULL
        THROW 50002, 'Database đã có user cùng tên nhưng SID khác login hiện tại; cần kiểm tra ánh xạ user trước khi cấp quyền.', 1;

    DECLARE @create_user nvarchar(max) =
        N'CREATE USER ' + QUOTENAME(@login) + N' FOR LOGIN ' + QUOTENAME(@login) + N';';
    EXEC sys.sp_executesql @create_user;
    SET @database_user = @login;
END;

IF @database_user <> N'dbo'
BEGIN
    DECLARE @grant_permissions nvarchar(max) =
        N'GRANT CONNECT TO ' + QUOTENAME(@database_user) + N'; ' +
        N'GRANT SELECT, INSERT, UPDATE, DELETE ON SCHEMA::dbo TO '
        + QUOTENAME(@database_user) + N';';
    EXEC sys.sp_executesql @grant_permissions;
END;
GO
```

Nếu ứng dụng chạy bằng Windows Service hoặc account khác, hãy cấp quyền cho account dịch vụ đó. Không cần tạo SQL Login hoặc lưu mật khẩu SQL Server trong file cấu hình.

## 2. Cài đặt website

Từ thư mục gốc repository, tạo môi trường Python và cài thư viện:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Mở `.env` và đặt `WEB_SESSION_SECRET` thành chuỗi ngẫu nhiên dài ít nhất 32 ký tự. Có thể tạo bằng lệnh:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

`DATABASE_URL` mẫu đã trỏ tới `localhost\SQLEXPRESS` với Windows Authentication. Nếu SQL Server dùng host hoặc instance khác, cập nhật URL nhưng không thêm username/password SQL Server. Khi chạy website qua HTTPS, đặt `WEB_COOKIE_SECURE=true`; khi thử trên localhost HTTP, giữ `false`.

Nếu PowerShell không cho kích hoạt virtual environment, có thể chạy trực tiếp `.venv\Scripts\python.exe -m pip install -r requirements.txt` và `.venv\Scripts\python.exe -m uvicorn web.app.main:app --reload`.

### Khởi tạo nhanh bằng `run.py`

Từ PowerShell tại thư mục repository, chạy:

```powershell
python run.py
```

Script tự tạo `.venv` nếu cần, cài thư viện, tạo `.env` cùng session secret ngẫu
nhiên, tạo `agent/.env`, khởi động Ollama nếu đã cài, kiểm tra model và database,
rồi mở website tại `http://127.0.0.1:8000` khi database đã sẵn sàng. Các dịch vụ
được mở trong cửa sổ tiến trình riêng. Script **không chạy hoặc sửa SQL/database**.

Nếu chưa chuẩn bị database, script sẽ báo các bước còn lại thay vì khởi động một
website không thể hoạt động: chạy hai file SQL theo thứ tự trong phần 1, cấp
quyền Windows account theo hướng dẫn, rồi chạy lại `python run.py`. Nếu Ollama
chưa có model, script sẽ in lệnh `ollama pull` cần chạy.

## 3. Tạo tài khoản website

Hai tài khoản demo được tạo bởi `database/Account.sql`. Để tạo tài khoản riêng, chạy từ thư mục gốc:

```powershell
python -m web.create_account --role nhanvien --username nhanvien2
```

Chương trình yêu cầu nhập mật khẩu mà không hiển thị trên màn hình; tài khoản mới cần mật khẩu tối thiểu 12 ký tự. Vai trò `quanly` được quản lý dữ liệu; `nhanvien` được xem dữ liệu và tạo đơn hàng. Không dùng lại mật khẩu Windows hoặc mật khẩu dịch vụ.

## 4. Cấu hình và chạy trợ lý AI

Trợ lý xuất hiện dưới dạng nút chat nổi sau khi đăng nhập. Tạo file cấu hình riêng:

```powershell
Copy-Item agent/.env.example agent/.env
```

**Support** là trợ lý duy nhất trong cửa sổ chat. Người dùng không chọn Local/Cloud; máy chủ tự điều phối backend.

Local AI dùng Ollama mặc định tại `http://127.0.0.1:11434/v1`. Cài và khởi động Ollama, tải model được cấu hình trong `AI_LOCAL_MODEL` (mặc định `qwen2.5:3b`).

Cloud AI dùng Gemini và mặc định tắt. Chỉ đặt `AI_CLOUD_ENABLED=true` sau khi API key/model và chính sách chia sẻ dữ liệu đã được kiểm tra. Không đưa API key vào mã nguồn hoặc gửi file `agent/.env` lên Git. Đọc [`agent.txt`](agent.txt) để biết luồng xử lý, quy tắc điều phối và các bước chẩn đoán.

Website vẫn có thể chạy khi chưa cấu hình provider AI; chat sẽ báo lỗi cấu hình khi được sử dụng. Local AI tra cứu dữ liệu Northwind bằng công cụ chỉ đọc. Cloud AI chỉ nhận các yêu cầu phân tích được phép và dữ liệu tổng hợp, không nhận thông tin cá nhân hay từng dòng đơn hàng.

## 5. Khởi động và sử dụng

```powershell
uvicorn web.app.main:app --reload
```

Mở `http://127.0.0.1:8000`, đăng nhập, rồi sử dụng các mục điều hướng hoặc nút ✦ ở góc màn hình để mở trợ lý. Tham số `--reload` dành cho phát triển; khi triển khai, chạy bằng process manager phù hợp và bật HTTPS.

## 6. Kiểm tra

```powershell
python -m pytest
```

Các bài kiểm tra dùng SQLite tạm. Chạy ứng dụng thực tế cần SQL Server, ODBC Driver và quyền truy cập database.
