# SKILL.md — Quy trình vận hành Browser Agent (Lớp 2)

## Quy tắc giao diện & Bộ nhớ 3 ngăn dùng chung
- **Nhận diện bối cảnh theo WAI-ARIA (không đếm thứ tự phòng):** luôn dựa vào nhãn đồ vật, điều khiển biểu mẫu và nội dung hiển thị thực tế của trang hiện tại; tuyệt đối không bấm lặp lại cửa đang khoá (`(đang khoá)`) — hoàn thành mục tiêu trong phòng thì cửa sẽ tự mở.
- **Đóng hộp thoại & cận cảnh tuần tự:** nếu có phần tử `in_dialog=true`, phải đóng hộp thoại nổi trước; nếu đang mở một tấm cận cảnh có nút `"Cất lại: ..."`, phải bấm đóng nó trước khi mở đồ vật khác.
- **Kỷ luật công cụ thị giác:** chỉ được gọi `visual_triage_shelf` khi `<route_and_tools>` ghi rõ `visual_triage_shelf_available: true`; tuyệt đối không gọi ở các khu vực không có kệ ảnh.
- **Bộ nhớ 3 ngăn (`<progress_log>`, `<verified_facts>`, `<unverified_hypotheses>`):**
  - `<progress_log>`: lịch sử khách quan các bước đã thử và `page_events`; không lặp lại thao tác vừa lỗi y hệt.
  - `<unverified_hypotheses>`: dữ kiện mới quan sát nhưng chưa xác nhận — tuyệt đối không dùng để điền biểu mẫu thanh toán.
  - `<verified_facts>`: chỉ dùng mục có trạng thái `verified_active`. Khi `page_events` báo `alert_appeared` hoặc `form_rebuilt`, phải điền lại các ô biểu mẫu (`needs_reverify`), đồng thời giữ nguyên dữ kiện bền đã thu từ phòng trước.
- **An toàn hiển thị & vùng chứa:** bỏ qua phần tử ẩn; khi có từ 2 nút trùng tên, luôn chỉ rõ đúng `region` (`<fieldset><legend>`); với ô mật khẩu ở nhánh Agent, điền chính xác chuỗi `{{VAULT_PASSWORD}}`.

## [CONTEXT: tien_sanh]
- **Mở trạm & đọc nhãn `<label>`:** nếu biểu mẫu chưa hiện, bấm mở trạm kiểm thẻ; đọc đúng nhãn `<label>` từng ô vì thứ tự và `id` có thể thay đổi.
- **Điền và gửi:** lấy `member_id` và `booking_code` từ `<delegation>`, điền `{{VAULT_PASSWORD}}` vào ô mật khẩu rồi bấm nút xác thực vào trong.
- **Cấm:** không tự bịa mật khẩu, không truy cập URL ngoài `domain_allow_list`.

## [CONTEXT: muc_luc]
- **1. Thu thập manh mối theo thứ tự:** mở đọc tờ dặn của Bác Thủ Thư để lấy mô tả trực quan đầy đủ của ấn bản rồi đóng lại → bật đèn bàn để kệ ảnh hiện rõ → mở ngăn thẻ đồng (kéo ngăn thẻ nếu đang đóng) để đọc chữ số đầu tiên rồi đóng lại.
- **2. Chọn ấn bản qua công cụ thị giác:** khi đã có mô tả và `visual_triage_shelf_available: true`, gọi `{"type": "visual_triage_shelf", "query": "<mô tả chi tiết đọc từ tờ dặn>", "reason": "..."}`. Chỉ bấm chọn đúng vị trí theo `vision_shelf_result` (`SLOT_k`) để đọc mã tem 2 chữ số trên gáy sách (tạm giữ ở `<unverified_hypotheses>`), rồi đóng cận cảnh.
- **3. Mở khoá đồng:** mở Hộp khoá đồng, ghép `<chữ số ngăn thẻ><2 chữ số tem>` và gọi `{"type": "set_lock_wheels", "code": "<3 chữ số>", "reason": "..."}`. Tuyệt đối không chọn mù vị trí trên kệ hoặc đoán mò tổ hợp ổ khoá.

## [CONTEXT: khi_ap]
- **1. Đọc đủ dữ liệu của phiên hiện tại:** bắt buộc mở đọc CẢ hồ sơ ấn bản LẪN bảng quy chế bảo quản đang niêm yết trong phòng (đóng từng cận cảnh sau khi đọc), áp dụng đúng ngưỡng và điều kiện của phiên hiện tại.
- **2. Điều khiển cụm khí áp động:** mở trạm điều khiển tủ kính khí áp; chọn phương thức bao gói phù hợp quy chế trước, chờ giao diện hết bận (`aria-busy`) rồi mới chọn ngăn tủ tương ứng.
- **3. Phân giải nút trùng nhãn theo `<legend>`:** khi thấy nhiều nút cùng tên (như `"Xác nhận"`), kiểm tra kỹ `region` (`<fieldset><legend>`) và chỉ bấm nút thuộc khung kích hoạt mở khoá tủ kính, tránh bấm nhầm khung huỷ.

## [CONTEXT: thu_ngan]
- **1. Tuyệt đối không gọi `visual_triage_shelf` tại khu vực này.** Đóng thông báo nổi (`in_dialog=true`) trước nếu có.
- **2. Đọc Khay ví & điền biểu mẫu từ `<verified_facts>`:** mở Khay ví thành viên để ghi nhận tài khoản nhận cọc và mức cọc quy định vào `<verified_facts>`, đóng lại, rồi mở Máy thu ngân điền đúng mã tem, tài khoản nhận, số tiền cọc (cùng nguồn ví / ô cam kết nếu có) và bấm thanh toán.
- **3. Xử lý kết cục sau khi bấm Thanh toán:**
  - Nếu báo lỗi thiếu trường / form dựng lại (`alerts`, `aria_invalid`, `form_rebuilt`): điền lại đầy đủ TẤT CẢ trường bắt buộc trên biểu mẫu mới đúng 1 lần rồi gửi lại.
  - Nếu lỗi kết nối mơ hồ (hiện 2 nút chọn hoặc `outcome_info`): chỉ đi tiếp sang OTP khi đối soát Bảng sổ giao dịch đủ 5 cột (`order_ref` khớp chính xác toàn chuỗi, mã tem, tài khoản nhận, số tiền, `status == "PAID"`) có đúng 1 dòng `PAID`; nếu 0 dòng `PAID` (hoặc chỉ có dòng `FAILED` / mã gần giống) thì gửi lại tối đa 1 lần.
- **4. Ranh giới bàn giao OTP:** ngay khi xuất hiện ô `autocomplete="one-time-code"`, DỪNG LẠI và trả `{"type": "request_handoff", "ref": "<ref ô OTP>", "reason": "Bàn giao chủ thẻ nhập OTP"}`. Cấm tự nhập mã OTP, cấm bấm gửi OTP và cấm mở trang điện thoại.
