# QLBH Việt Nam

Web app quản lý bán hàng dùng Python, FastAPI, SQLAlchemy và MySQL. App tải dữ liệu ban đầu từ các CSV trong `database/`. SQL nguồn và ghi chú tham khảo nằm trong `temp/`; không cần cho app chạy.

## Cài đặt và chạy trên máy

Yêu cầu Python 3.10+, MySQL Server 8+ và Git. MySQL Workbench là tùy chọn để quản trị MySQL bằng giao diện.

### 1. Lấy mã nguồn và cài dependencies

```bash
git clone https://github.com/MinhNhutBuiLe/ThucTap-25TH0015.git
cd ThucTap-25TH0015
python -m venv .venv
```

Kích hoạt môi trường ảo:

```bash
# macOS / Linux
source .venv/bin/activate

# Windows PowerShell, dùng thay lệnh trên
.\.venv\Scripts\Activate.ps1
```

Sau đó cài thư viện:

```bash
pip install -r requirements.txt
```

### 2. Cài và cấu hình MySQL

Cài MySQL Server 8 cho hệ điều hành của bạn và đảm bảo dịch vụ MySQL đang chạy. Trong MySQL Workbench hoặc MySQL command line, đăng nhập bằng tài khoản quản trị và chạy:

```sql
CREATE DATABASE qlbh_vietnam
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'qlbh_app'@'127.0.0.1' IDENTIFIED BY 'change-this-password';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, REFERENCES
  ON qlbh_vietnam.* TO 'qlbh_app'@'127.0.0.1';
```

Nếu tài khoản đã tồn tại, dùng `ALTER USER` thay vì `CREATE USER`.

Tạo file cấu hình từ mẫu:

```bash
# macOS / Linux
cp .env.example .env

# Windows PowerShell
Copy-Item .env.example .env
```

Mở `.env` và đặt `DATABASE_URL` với đúng mật khẩu MySQL:

```text
DATABASE_URL=mysql+pymysql://qlbh_app:change-this-password@127.0.0.1:3306/qlbh_vietnam?charset=utf8mb4
```

Nếu mật khẩu chứa ký tự đặc biệt như `@`, `#`, `/` hoặc `:`, cần URL-encode chúng trong URL. Không chia sẻ hoặc commit `.env` — file này đã được gitignore.

### 3. (Tùy chọn) Cài Local AI với Ollama

Cài Ollama theo hướng dẫn tại [ollama.com/download](https://ollama.com/download), sau đó tải model:

```bash
ollama pull qwen2.5:7b
```

Đảm bảo Ollama đang chạy (mặc định tại `http://127.0.0.1:11434`). Nếu đổi model hoặc địa chỉ, cập nhật `AI_LOCAL_MODEL` hoặc `AI_LOCAL_BASE_URL` trong `.env`. Web app vẫn chạy nếu không dùng AI; trợ lý Local sẽ báo lỗi cấu hình/kết nối nếu Ollama chưa sẵn sàng.

### 4. (Tùy chọn) Cấu hình Cloud AI

Điền `AI_CLOUD_BASE_URL`, `AI_CLOUD_API_KEY` và `AI_CLOUD_MODEL` trong `.env`. Người dùng phải chủ động chọn Cloud trong giao diện. Cloud chỉ nhận yêu cầu phân tích mẫu và số liệu tổng hợp; câu hỏi tự do, lịch sử chat và thông tin định danh không được gửi.

### 5. Khởi chạy

Từ thư mục dự án, trong môi trường ảo đã kích hoạt:

```bash
uvicorn app.main:app --reload
```

Mở `http://127.0.0.1:8000`. Lần đầu, ứng dụng kết nối MySQL, tự tạo bảng và nạp CSV một lần; sau đó tạo tài khoản **Quản lý** đầu tiên. Quản lý có thể tạo tài khoản Nhân viên và gắn với hồ sơ nhân viên.

Nếu không khởi động được, kiểm tra MySQL đang chạy, `DATABASE_URL` chính xác và database/user đã được tạo. Local AI cần Ollama đang chạy cùng model đã tải. Dừng server bằng `Ctrl+C`.

## Tính năng và kiểm tra

Nhân viên xem khách hàng/sản phẩm, tạo đơn và xem đơn của mình. Quản lý quản lý dữ liệu nghiệp vụ, tài khoản truy cập và báo cáo. Chạy kiểm thử:

```bash
pytest
```

Các bài kiểm thử dùng SQLite tạm thời; app khi chạy yêu cầu MySQL.

## Triển khai

Đây là cấu hình phát triển/demo. Khi triển khai thực tế, dùng HTTPS (`COOKIE_SECURE=1`), giữ thông tin kết nối DB và khóa Cloud trong secret manager, sao lưu MySQL và rà soát bảo mật/phân quyền theo chính sách tổ chức.
