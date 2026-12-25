# Hướng dẫn trợ lý AI Northwind

Thư mục này chứa phần xử lý trợ lý AI của website Northwind. Website cung cấp giao diện chat; FastAPI xác thực phiên đăng nhập và chuyển yêu cầu tới `assistant.py`. Trợ lý dùng cùng database cấu hình cho website và chỉ đọc dữ liệu.

## Cấu hình

Từ thư mục gốc repository, sao chép file mẫu:

```powershell
Copy-Item agent/.env.example agent/.env
```

Các thiết lập chính:

| Biến | Ý nghĩa |
|---|---|
| `AI_CLOUD_ENABLED` | Cho phép Support điều phối sang Gemini: `true` hoặc `false` |
| `AI_PROVIDER_TIMEOUT_SECONDS` | Timeout cho mỗi provider, mặc định `30` giây |
| `AI_LOCAL_BASE_URL` | Địa chỉ API OpenAI-compatible của Ollama |
| `AI_LOCAL_API_KEY` | API key nếu Ollama yêu cầu; giá trị mặc định là `ollama` |
| `AI_LOCAL_MODEL` | Tên model đã cài trong Ollama |
| `AI_CLOUD_BASE_URL` | API OpenAI-compatible của Gemini |
| `AI_CLOUD_API_KEY` | API key Gemini; giữ bí mật |
| `AI_CLOUD_MODEL` | Tên model Gemini; mẫu hiện tại dùng `gemini-3.5-flash-lite` |

Cài thư viện từ thư mục gốc:

```powershell
python -m pip install -r requirements.txt
```

File cấu hình website `.env` cần có `DATABASE_URL` hợp lệ; khởi tạo database và `WEB_SESSION_SECRET` theo hướng dẫn trong README gốc. Tiến trình cần được cấp quyền đọc các bảng Northwind. Không commit `agent/.env`, API key hoặc thông tin nhạy cảm.

## Khởi động

Với Ollama, cài đặt và chạy Ollama, tải model tương ứng với `AI_LOCAL_MODEL` (ví dụ `ollama pull qwen2.5:3b`), sau đó chạy website từ thư mục gốc:

```powershell
uvicorn web.app.main:app --reload
```

Đăng nhập website, mở nút ✦ tên **Support**. Người dùng chỉ nhập câu hỏi; không chọn backend. Cloud chỉ được gọi khi `AI_CLOUD_ENABLED=true`, API key/model hợp lệ và yêu cầu thuộc phạm vi phân tích. Provider chưa sẵn sàng phải báo lỗi rõ ràng; không cần cấu hình AI để khởi động website.

## Cách hoạt động

1. Trình duyệt gửi yêu cầu qua API của website; không gọi trực tiếp database hoặc provider và không nhận API key.
2. Endpoint chat yêu cầu đăng nhập và quyền `data.read`.
3. Support điều phối server-side: tra cứu/khách hàng/đơn hàng ưu tiên Local; yêu cầu phân tích doanh thu có thể định tuyến Cloud khi được bật.
4. Ngôn ngữ trả lời tương ứng với câu hỏi mới nhất; Support không mặc định trả lời tiếng Việt và không lấy ngôn ngữ từ history cũ.
5. Local AI gửi hội thoại tới Ollama và có thể gọi các công cụ tìm sản phẩm, khách hàng, đơn hàng hoặc tổng hợp doanh thu. Truy vấn có tham số và giới hạn kết quả.
6. Cloud AI chỉ nhận câu hỏi phân tích và dữ liệu tổng hợp. Máy chủ không gửi thông tin cá nhân, từng dòng đơn hàng hoặc lịch sử chat sang Gemini.
7. Trợ lý không tạo, sửa hay xóa dữ liệu. Hội thoại lưu tạm trong bộ nhớ trang và bị xóa khi tải lại hoặc đăng xuất.

Kết quả do mô hình tạo có thể không chính xác. Kiểm chứng số liệu quan trọng bằng báo cáo của website hoặc database. Dataset Northwind là dữ liệu mẫu lịch sử; tiền tệ gốc là USD.

## Bảo mật và chẩn đoán

- Chỉ dùng endpoint Ollama và Cloud AI đáng tin cậy. Dữ liệu hội thoại và kết quả truy vấn Local AI được gửi tới `AI_LOCAL_BASE_URL`.
- Không bật Cloud nếu chính sách dữ liệu không cho phép gửi số liệu tổng hợp tới nhà cung cấp.
- Dùng HTTPS khi triển khai công khai; không để Ollama hoặc file cấu hình có thể truy cập công khai.
- **401:** đăng nhập lại. **403:** kiểm tra quyền đọc của tài khoản. **Lỗi model/provider:** kiểm tra URL, model, dịch vụ AI và API key. **Lỗi database:** kiểm tra `DATABASE_URL`, schema Northwind và quyền Windows Authentication.
- Xem [`../agent.txt`](../agent.txt) để biết chi tiết luồng dữ liệu, cấu hình đầy đủ và hướng dẫn vận hành.
