# Tệp lưu trữ và dữ liệu tham khảo

Các tệp trong thư mục này không được ứng dụng đọc khi chạy:

- `CSDL QLBH VietNam.sql`: script T-SQL nguồn dành cho SQL Server.
- `Nguon tham khao.txt`: ghi chú nguồn tham khảo.
- `database/*.csv`: bản xuất tham khảo của các bảng; ứng dụng hiện truy vấn MySQL trực tiếp và không tự nhập/đồng bộ CSV.

Bản script MySQL để tạo schema và nạp dữ liệu mẫu được chuyển đổi riêng tại `../database/QLBH_VietNam_MySQL.sql`. Các view/stored procedure riêng của SQL Server không được chuyển đổi vì ứng dụng không sử dụng chúng.
