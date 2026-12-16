# QLBH Việt Nam

Web app bán hàng dùng Python, FastAPI, SQLAlchemy và Microsoft SQL Server. SQL Server là nguồn dữ liệu duy nhất khi chạy ứng dụng. Script T-SQL và dữ liệu mẫu nằm ở `database/QLBH-northwindDatabase.sql`. Các CSV và script MySQL không còn được app sử dụng.

## Cài đặt và chạy

Yêu cầu Python 3.10+, Microsoft SQL Server, Git và Microsoft ODBC Driver 18 for SQL Server. SQL Server Management Studio (SSMS) được khuyến nghị để quản trị database.

### 1. Lấy mã nguồn

```bash
git clone https://github.com/MinhNhutBuiLe/ThucTap-25TH0015.git
cd ThucTap-25TH0015
python -m venv .venv
```

Kích hoạt môi trường ảo:

```bash
# macOS / Linux
source .venv/bin/activate

# Windows PowerShell
.\.venv\Scripts\Activate.ps1
```

Cài dependencies:

```bash
pip install -r requirements.txt
```

Cài Microsoft ODBC Driver 18 for SQL Server theo hệ điều hành nếu máy chưa có.

### 2. Chuẩn bị database

Mở `database/QLBH-northwindDatabase.sql` trong SSMS và chạy script. Script tạo/chọn database `QLBH_ThucHanh`, sau đó tạo các bảng, dữ liệu mẫu cùng các view/procedure nguồn. Chỉ chạy một lần vì script có lệnh xóa và tạo lại đối tượng.

Tạo SQL login và user dành cho ứng dụng (đổi mật khẩu mẫu trước khi chạy):

```sql
CREATE LOGIN qlbh_app WITH PASSWORD = 'change-this-password';
USE QLBH_ThucHanh;
CREATE USER qlbh_app FOR LOGIN qlbh_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON SCHEMA::dbo TO qlbh_app;
GRANT CREATE TABLE TO qlbh_app;
GRANT ALTER ON SCHEMA::dbo TO qlbh_app;
```

App chỉ tạo hai bảng quản trị riêng `dbo.users` và `dbo.sessions`; các bảng QLBH phải được nạp trước.

### 3. Cấu hình kết nối

```bash
# macOS / Linux
cp .env.example .env

# Windows PowerShell
Copy-Item .env.example .env
```

Sửa `DATABASE_URL` trong `.env` với máy chủ, SQL login và mật khẩu thực tế:

```text
DATABASE_URL=mssql+pyodbc://qlbh_app:change-this-password@localhost/QLBH_ThucHanh?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes
```

Nếu dùng instance như `SQLEXPRESS`, thay `localhost` bằng `localhost%5CSQLEXPRESS`. Mật khẩu có ký tự đặc biệt trong URL cần được URL-encode. `TrustServerCertificate=yes` phù hợp cho phát triển cục bộ; triển khai thực tế nên cấu hình chứng chỉ TLS hợp lệ. Không đưa `.env` chứa thông tin xác thực lên GitHub; file này đã được gitignore.

### 4. (Tùy chọn) Local AI và Gemini

Để dùng Local AI, cài Ollama theo hướng dẫn tại [ollama.com/download](https://ollama.com/download), chạy `ollama pull qwen2.5:3b` và đảm bảo Ollama đang chạy tại URL cấu hình trong `.env`. Nếu model hoặc URL khác, sửa `AI_LOCAL_MODEL`/`AI_LOCAL_BASE_URL`.

Gemini API là tùy chọn. Cấu hình mẫu đã đặt endpoint tương thích OpenAI của Google và model `gemini-2.5-flash`; `AI_CLOUD_API_KEY` được để trống nên Gemini chưa được bật. Khi sẵn sàng, tạo API key trong Google AI Studio rồi tự điền vào biến này trong `.env`. Gemini chỉ nhận yêu cầu phân tích cố định và số liệu tổng hợp khi người dùng chủ động chọn; không gửi thông tin định danh, dữ liệu chi tiết hoặc lịch sử chat.

### 5. Khởi chạy

Từ thư mục dự án, trong môi trường ảo:

```bash
uvicorn app.main:app --reload
```

Mở `http://127.0.0.1:8000` và tạo tài khoản **Quản lý** đầu tiên. Quản lý có thể tạo tài khoản Nhân viên và gắn với hồ sơ nhân viên.

## Tính năng và kiểm tra

Nhân viên xem khách hàng/sản phẩm, tạo đơn và xem đơn của mình. Quản lý quản lý dữ liệu nghiệp vụ có khóa chính, tài khoản truy cập và báo cáo. Với bảng phụ không khai báo khóa chính trong schema nguồn, app cho xem/thêm nhưng khóa thao tác sửa/xóa để tránh cập nhật nhầm nhiều dòng. Chạy kiểm thử:

```bash
pytest
```

Kiểm thử dùng SQLite tạm để kiểm tra logic; môi trường chạy thực tế cần SQL Server và ODBC Driver 18.

## Triển khai

Đây là cấu hình phát triển/demo. Khi triển khai thực tế, dùng HTTPS (`COOKIE_SECURE=1`), giữ thông tin kết nối DB và khóa Cloud trong secret manager, sao lưu SQL Server và rà soát bảo mật/phân quyền theo chính sách tổ chức.
