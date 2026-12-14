# QLBH Việt Nam

Ứng dụng web quản lý bán hàng dựa trên CSV trong `database/`. Backend dùng Python, FastAPI, SQLAlchemy và MySQL; giao diện tiếng Việt dùng HTML/CSS/JavaScript.

## MySQL và chạy ứng dụng

Yêu cầu Python 3.10+ và MySQL 8+. Tạo database và tài khoản ứng dụng trong MySQL:

```sql
CREATE DATABASE qlbh_vietnam
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'qlbh_app'@'127.0.0.1' IDENTIFIED BY 'change-this-password';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE
  ON qlbh_vietnam.* TO 'qlbh_app'@'127.0.0.1';
```

Tạo môi trường và cấu hình kết nối:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Sửa `DATABASE_URL` trong `.env`, ví dụ:

```text
DATABASE_URL=mysql+pymysql://qlbh_app:change-this-password@127.0.0.1:3306/qlbh_vietnam?charset=utf8mb4
```

Khởi chạy:

```bash
uvicorn app.main:app --reload
```

Mở `http://127.0.0.1:8000`. Lần đầu, ứng dụng tạo schema và nạp CSV vào MySQL một lần, sau đó yêu cầu tạo tài khoản **Quản lý** đầu tiên. Quản lý có thể tạo tài khoản Nhân viên và gắn với hồ sơ nhân viên. Nhân viên được xem khách hàng/sản phẩm, tạo đơn và xem đơn của mình; Quản lý có CRUD dữ liệu nghiệp vụ, quản lý tài khoản và xem báo cáo. MySQL giữ các khóa ngoại và từ chối xóa bản ghi còn được tham chiếu.

## Local AI và Cloud AI

Mô hình mặc định là **Local AI qua Ollama**; Local AI có các công cụ đọc dữ liệu theo quyền của vai trò đăng nhập. Cài/chạy Ollama, tải model hỗ trợ tool calling, rồi đặt trong `.env`:

```text
AI_DEFAULT_PROVIDER=local
AI_LOCAL_BASE_URL=http://127.0.0.1:11434/v1
AI_LOCAL_API_KEY=ollama
AI_LOCAL_MODEL=qwen2.5:7b
```

```bash
ollama pull qwen2.5:7b
ollama serve
```

Cloud AI dùng endpoint tương thích OpenAI, cấu hình độc lập với Local AI:

```text
AI_CLOUD_BASE_URL=https://api.openai.com/v1
AI_CLOUD_API_KEY=...
AI_CLOUD_MODEL=gpt-4o-mini
```

Người dùng chọn Local hoặc Cloud trong giao diện. Không có tự động chuyển dự phòng. Cloud chỉ có các mẫu phân tích số liệu tổng hợp theo năm/danh mục; backend không gửi câu hỏi tự do, lịch sử chat, tên/địa chỉ/điện thoại khách hàng, chi tiết đơn hoặc kết quả tra cứu. Thiếu cấu hình sẽ báo lỗi rõ ràng, không tự chuyển sang provider còn lại. Có thể thay `AI_CLOUD_BASE_URL` để dùng nhà cung cấp tương thích OpenAI khác.

## Kiểm tra

```bash
pytest
```

Các bài kiểm tra dùng SQLite tạm thời cô lập; cấu hình chạy ứng dụng thực tế vẫn yêu cầu `DATABASE_URL` trỏ đến MySQL.

## Lưu ý triển khai

Đây là nền tảng phát triển/demo. Khi triển khai thực tế, hãy dùng HTTPS (`COOKIE_SECURE=1`), giữ thông tin kết nối DB và khóa Cloud trong secret manager, sao lưu MySQL và rà soát xác thực/phân quyền theo chính sách dữ liệu của tổ chức.
