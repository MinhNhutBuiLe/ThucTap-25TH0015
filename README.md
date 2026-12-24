# Northwind ERP & Supply Chain

Website quản lý dữ liệu Northwind được đặt trong `web/`; dịch vụ trợ lý AI nằm trong `agent/` và được tích hợp với website qua cửa sổ chat sau khi đăng nhập. Website có đăng nhập với hai vai trò `quanly` và `nhanvien`.

## Yêu cầu

- Python 3.10+
- SQL Server Express với instance `SQLEXPRESS`
- Microsoft ODBC Driver 18 for SQL Server

## Cài đặt và cấu hình

Tạo database mẫu bằng SSMS bằng cách chạy `database/QLBH-northwindDatabase.sql`. Script tạo lại các bảng nghiệp vụ nên chỉ chạy trên database mới hoặc khi có thể xóa dữ liệu hiện có. Sau đó chạy `database/Account.sql` trong SSMS để tạo bảng tài khoản, role và quyền (`quanly`, `nhanvien`), đồng thời tạo sẵn hai tài khoản website:

| Tên đăng nhập | Mật khẩu | Quyền |
|---|---|---|
| `quanly` | `123456` | Xem dữ liệu, quản lý dữ liệu, tạo đơn hàng |
| `nhanvien` | `123456` | Xem dữ liệu, tạo đơn hàng |

Mật khẩu mặc định yếu, chỉ dùng cho demo cục bộ. Không triển khai công khai hoặc dùng dữ liệu thật với các tài khoản này. Chạy lại `Account.sql` sẽ đặt lại mật khẩu và role của hai tài khoản này theo cấu hình demo.

Website dùng **Windows Authentication** để kết nối SQL Server. Trong SSMS, kết nối bằng Windows Authentication với đúng Windows account sẽ chạy Uvicorn (hoặc account dịch vụ chạy app), rồi chạy đoạn SQL dưới đây trong database `QLBH_ThucHanh` để cấp quyền cho Windows login hiện tại. Script tìm user database theo SID trước khi tạo user mới; nếu login đã được ánh xạ thành `dbo`, nó không cấp quyền thừa vì `dbo` đã có toàn quyền:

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
        N'GRANT SELECT, INSERT, UPDATE, DELETE ON SCHEMA::dbo TO ' + QUOTENAME(@database_user) + N';';
    EXEC sys.sp_executesql @grant_permissions;
END;

PRINT N'Kiểm tra và cấp quyền hoàn tất!';
GO
```

Lỗi SQL Server **15063** có nghĩa login đã có user trong database dưới tên khác. Vì vậy, chỉ kiểm tra `DATABASE_PRINCIPAL_ID(@login)` rồi `CREATE USER ... FOR LOGIN` vẫn có thể gây lỗi; lỗi này không chứng minh rằng `GRANT` cho `dbo` là nguyên nhân. Đoạn script trên xử lý trường hợp ánh xạ khác tên bằng SID, đồng thời bỏ qua việc cấp quyền nếu principal là `dbo`.

Không cần tạo SQL Login hoặc đưa username/password SQL Server vào `.env`. Nếu ứng dụng chạy dưới tài khoản Windows khác (ví dụ Windows Service), kết nối và cấp quyền cho đúng tài khoản dịch vụ đó.

Tạo môi trường và file cấu hình trong thư mục gốc repo:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Khi dùng trợ lý AI, sao chép `agent/.env.example` thành `agent/.env` và cấu hình Ollama local (mặc định) hoặc Gemini. Client AI đã nằm trong `requirements.txt`. Không commit `agent/.env` hoặc API key. Hướng dẫn chi tiết về luồng tích hợp, dữ liệu gửi đến từng provider và vận hành nằm trong [`agent.txt`](agent.txt).

`.env.example` đã cấu hình `DATABASE_URL` theo SQL Server Express với Windows Authentication. Nếu dùng server/instance khác, sửa host trong URL; giữ URL không có username/password. Chỉ cần thêm `WEB_SESSION_SECRET` ngẫu nhiên dài tối thiểu 32 ký tự. Tên đăng nhập, mật khẩu băm và role website được lưu trong SQL, không lưu trong `.env`. Ví dụ tạo khóa trên PowerShell:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Hai tài khoản mặc định lưu mật khẩu dưới dạng PBKDF2 hash cùng salt. Để tạo thêm tài khoản với mật khẩu riêng, chạy lệnh sau trong thư mục repo. Chương trình sẽ hỏi mật khẩu mà không hiển thị trên màn hình:

```powershell
python -m web.create_account --role nhanvien --username nhanvien2
```

Tài khoản tạo thêm cần mật khẩu ít nhất 12 ký tự. Không dùng chung mật khẩu website với tài khoản Windows. Với truy cập qua HTTPS, đặt `WEB_COOKIE_SECURE=true`; khi phát triển trên localhost HTTP, để `false`.

Ví dụ `DATABASE_URL` với SQLExpress và Windows Authentication:

```text
mssql+pyodbc://@localhost\SQLEXPRESS/QLBH_ThucHanh?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes
```

Ứng dụng không tự tạo hoặc thay đổi schema Northwind; Windows login dùng để chạy ứng dụng cần quyền `SELECT`, `INSERT`, `UPDATE`, `DELETE` trên schema `dbo`.

## Chạy website

```powershell
uvicorn web.app.main:app --reload
```

Mở `http://127.0.0.1:8000`. Tất cả API nghiệp vụ yêu cầu đăng nhập. Quyền được truy vấn từ các bảng `AppRoles`, `AppPermissions`, `RolePermissions`; `quanly` được thêm/sửa/xóa dữ liệu và tạo đơn hàng; `nhanvien` có quyền xem và tạo đơn hàng nhưng không được thay đổi dữ liệu nghiệp vụ. Backend kiểm tra quyền đã gán trong SQL ở từng yêu cầu.

## Trợ lý AI

Sau khi đăng nhập, mở nút ✦ ở góc dưới để chat. Local AI dùng Ollama và có thể tra cứu sản phẩm, khách hàng, đơn hàng và số liệu Northwind; công cụ chỉ đọc. Cloud AI chỉ chạy ba mẫu phân tích trên dữ liệu tổng hợp và không gửi thông tin chi tiết khách hàng/đơn hàng. Cả hai chế độ cần cấu hình riêng; API được bảo vệ bằng cùng phiên đăng nhập và quyền đọc dữ liệu của website.

## Thư mục `agent`

`agent/assistant.py` chứa prompt, công cụ truy vấn chỉ đọc và tích hợp OpenAI-compatible cho Ollama/Gemini. Cấu hình AI mẫu nằm trong `agent/.env.example`; dependency client AI được cài cùng `requirements.txt`.

## Kiểm tra

```powershell
python -m pytest
```

Các bài kiểm tra dùng SQLite tạm cho dữ liệu nghiệp vụ; chạy website thật cần SQL Server và ODBC Driver.
