# QLBH Việt Nam

Web app bán hàng dùng Python, FastAPI, SQLAlchemy và MySQL. MySQL là nguồn dữ liệu duy nhất khi chạy ứng dụng. Script MySQL tạo schema và nạp dữ liệu nằm ở `database/QLBH_VietNam_MySQL.sql`. Các CSV trong `temp/database/` chỉ là bản lưu tham khảo; app không đọc hoặc đồng bộ từ chúng. SQL Server nguồn T-SQL và ghi chú cũng được lưu trong `temp/`.

## Cài đặt và chạy

Yêu cầu Python 3.10+, MySQL Server 8+ và Git. MySQL Workbench là tùy chọn để quản trị database.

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

### 2. Tạo database và nạp dữ liệu QLBH

Đảm bảo MySQL Server 8+ đang chạy. Tạo schema và nạp các bảng/dữ liệu mẫu bằng MySQL Workbench (mở rồi thực thi `database/QLBH_VietNam_MySQL.sql`) hoặc command line:

```bash
mysql -u root -p < database/QLBH_VietNam_MySQL.sql
```

Script tạo database `qlbh_vietnam`, 13 bảng và dữ liệu mẫu. Chỉ chạy một lần trên database rỗng; không chạy lại trên database đã có dữ liệu vì các hàng mẫu sẽ bị trùng. Script cũ trong `temp/` là T-SQL cho SQL Server và không cần chạy. Các view/stored procedure riêng của SQL Server không được chuyển đổi vì web app không sử dụng chúng.

Sau đó tạo user dành riêng cho ứng dụng:

```sql
CREATE USER 'qlbh_app'@'127.0.0.1' IDENTIFIED BY 'change-this-password';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, REFERENCES
  ON qlbh_vietnam.* TO 'qlbh_app'@'127.0.0.1';
```

Nếu user đã tồn tại, dùng `ALTER USER` thay vì `CREATE USER`.

### 3. Cấu hình kết nối

```bash
# macOS / Linux
cp .env.example .env

# Windows PowerShell
Copy-Item .env.example .env
```

Sửa `DATABASE_URL` trong `.env` với database, user và mật khẩu MySQL thực tế:

```text
DATABASE_URL=mysql+pymysql://qlbh_app:change-this-password@127.0.0.1:3306/qlbh_vietnam?charset=utf8mb4
```

Nếu mật khẩu có ký tự đặc biệt như `@`, `#`, `/` hoặc `:`, hãy URL-encode chúng. Không đưa `.env` chứa thông tin xác thực lên GitHub; file này đã được gitignore.

### 4. (Tùy chọn) Local AI và Cloud AI

Để dùng Local AI, cài Ollama theo hướng dẫn tại [ollama.com/download](https://ollama.com/download), chạy `ollama pull qwen2.5:7b` và đảm bảo Ollama đang chạy tại URL cấu hình trong `.env`. Nếu model hoặc URL khác, sửa `AI_LOCAL_MODEL`/`AI_LOCAL_BASE_URL`.

Cloud AI không bắt buộc. Điền `AI_CLOUD_BASE_URL`, `AI_CLOUD_API_KEY`, `AI_CLOUD_MODEL` nếu muốn bật. Cloud chỉ nhận yêu cầu phân tích cố định và số liệu tổng hợp khi người dùng chủ động chọn; không gửi thông tin định danh, dữ liệu chi tiết hoặc lịch sử chat.

### 5. Khởi chạy

Từ thư mục dự án, trong môi trường ảo:

```bash
uvicorn app.main:app --reload
```

Mở `http://127.0.0.1:8000` và tạo tài khoản **Quản lý** đầu tiên. App chỉ tạo hai bảng quản trị riêng `users` và `sessions`; không tạo lại hay nạp dữ liệu vào các bảng QLBH. Quản lý có thể tạo tài khoản Nhân viên và gắn với hồ sơ nhân viên.

Nếu app không khởi động, kiểm tra MySQL đang chạy, `DATABASE_URL` chính xác và schema QLBH đã được nạp vào đúng database. Dừng server bằng `Ctrl+C`.

## Tính năng và kiểm tra

Nhân viên xem khách hàng/sản phẩm, tạo đơn và xem đơn của mình. Quản lý quản lý dữ liệu nghiệp vụ có khóa chính, tài khoản truy cập và báo cáo. Với bảng phụ không khai báo khóa chính trong schema nguồn, app cho xem/thêm nhưng khóa thao tác sửa/xóa để tránh cập nhật nhầm nhiều dòng. Chạy kiểm thử:

```bash
pytest
```

Kiểm thử dùng SQLite tạm để kiểm tra logic; môi trường chạy thực tế cần MySQL.

## Triển khai

Đây là cấu hình phát triển/demo. Khi triển khai thực tế, dùng HTTPS (`COOKIE_SECURE=1`), giữ thông tin kết nối DB và khóa Cloud trong secret manager, sao lưu MySQL và rà soát bảo mật/phân quyền theo chính sách tổ chức.
