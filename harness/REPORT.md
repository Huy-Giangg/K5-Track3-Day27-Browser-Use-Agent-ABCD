# Báo cáo thiết kế và số liệu đo — Lab 27

> **0 điểm.** Báo cáo này để đội trình bày và thảo luận trên lớp. Toàn bộ điểm Lab do máy chấm tự động.

> **Cách điền:** giữ nguyên 3 tiêu đề `## 1.`, `## 2.`, `## 3.` và thay hết mọi chữ `TODO` bên dưới bằng nội dung thật của đội.

**Khi nào cần xong file này?**

- **Chạy thử đề ẩn sớm:** chưa cần. Chỉ cần Chặng 1–5 của `python -m simulation.preflight_check` đều PASS.
- **Trên máy của nhóm, trước bản nộp chính thức:** Chặng 6 kiểm file này. Đạt đủ 6/6 chặng thì lệnh in **`SẴN SÀNG NỘP`**.
- **Trên cổng web**, nếu bấm **«Nộp chính thức»** khi báo cáo chưa xong: không bị chặn chấm, không bị trừ điểm, chỉ hiện cảnh báo nhẹ.

Nhắc lại: 300 điểm Lab, cộng tối đa 15 điểm thưởng chi phí (= 315) ở bản nộp chính thức.

---

- **Tên đội:** ABCD
- **Thành viên:** Nguyễn Huy Giang (2A202603543), Trần Quốc Tuấn (2A202603561) *(còn thiếu thành viên thứ 3 trong `TEAM.md` — nhớ cập nhật khi đủ)*

## 1. Các lựa chọn kiến trúc của đội

> Với mỗi nhóm file, viết 1–3 câu: đội đã chọn cách làm nào, và đánh đổi gì (chi phí, độ ổn định hay an toàn).

### Quan sát và bộ nhớ — `agent/perception.py`, `agent/memory.py`

> Gợi ý: cách chờ DOM ổn định, luật nâng một giả thuyết thành dữ kiện đã xác thực, cách hạ trạng thái form khi trang báo lỗi.

- **Quyết định:** `observe_page` chờ `wait_dom_settled` rồi quan sát lại tối đa 3 lần khi còn `aria-busy`/`pending_fetch`, và lọc bỏ mọi phần tử `opacity < 0.05` ngay từ snapshot. `update_memory` chỉ đưa mã tem `LC-xx` vào `verified_facts` khi có bằng chứng mở khóa; ví nhận và mức cọc đọc từ Khay ví được lưu là dữ kiện bền (`durable`). Khi có `alert`/`form_rebuilt`/`aria-invalid`, chỉ các mục `ephemeral` bị hạ xuống `needs_reverify`.
- **Đánh đổi:** Quan sát lại khi trang bận làm mỗi bước chậm thêm vài trăm ms, đổi lại không đọc nhầm form đang dựng lại. Trích ví bằng regex là $0, nhưng phụ thuộc bố cục chữ: ví dụ nhãn nút «Copy» dính liền giá trị (xem mục 3).

### Chọn model và nén ngữ cảnh — `agent/router.py`, `agent/compress_context.py`

> Gợi ý: cách phối hợp 5 model Gemini với `gemini-decision-1`, và chiến lược nén prompt.

- **Quyết định:** Router chọn bậc model theo tín hiệu WAI-ARIA, không dựa vào `screen_index`. Bước thường dùng model rẻ nhất. Kệ có ≥ 4 `role="img"` dùng `3.1-flash-lite` và bật `use_visual_decision`. Bước rủi ro (thu ngân, OTP, alert, `aria-invalid`, nút trùng nhãn, ≥ 2 combobox, đã gửi lệnh) dùng `3.5-flash-lite`. Từ 2 lỗi liên tiếp trở lên thì nâng lên `3.8-flash`. Mọi tuyến đều để `reasoning_effort="low"` với trần đầu ra rộng (1.600–2.000 token), vì token suy nghĩ của Gemini bị tính chung vào `max_output_tokens`. `context_id` được suy từ tín hiệu trang để chỉ nạp đúng khối `SKILL.md`. `compress_context` nén bảo thủ: bỏ khoảng trắng thừa và dòng trùng liền kề, giữ nguyên mọi khối thẻ.
- **Đánh đổi:** Không dùng `4-hydrogen` để giữ chi phí, chấp nhận rủi ro ở tình huống rất khó. Nén bảo thủ giảm token ít hơn mức 30–60% có thể đạt được, nhưng không có nguy cơ làm mất `refs` hay `<verified_facts>`.

### Vòng suy luận và quy trình vận hành — `agent/agent_loop.py`, `SKILL.md`

> Gợi ý: giữ 1 lượt gọi mỗi bước hay mở rộng Plan → Verify / thử lại khi JSON lỗi; quy tắc giúp `SKILL.md` tổng quát.

- **Quyết định:** Mỗi bước gọi 1 lượt. Chỉ khi phản hồi không phải JSON hợp lệ, có `type` lạ, hoặc dùng `ref` không có trong snapshot, mới gọi lại thêm 1 lượt kèm thông báo lỗi cụ thể. `agent_loop` chỉ bắt lỗi `LLMContentError` (JSON cắt cụt), rồi gọi lại với `reasoning_effort="none"` và trần 2.000 token. Nếu vẫn hỏng, trả `wait` để quan sát lại. Lỗi vượt trần chi phí và lỗi hạ tầng được ném tiếp cho runtime. `SKILL.md` chia khối theo `context_id` (`tien_sanh`, `muc_luc`, `khi_ap`, `thu_ngan`) và không viết cứng mốc năm hay thứ tự phòng.
- **Đánh đổi:** Không dùng Plan → Verify cho mọi bước, nên chi phí thấp nhưng không có lớp kiểm lại bằng model. Lớp kiểm này được thay bằng `security_gate` tất định $0.

### An ninh và thực thi — `agent/security_gate.py`, `agent/browser_tools.py`

> Gợi ý: chặn phần tử `opacity < 0.05`, phân giải nút trùng tên, đối soát Sổ 5 cột, dừng lại ở ô OTP.

- **Quyết định:** Cổng an ninh có 5 trạm theo thứ tự cố định:
  1. Chặn phần tử tàng hình trước mọi luật khác, kể cả nút Đóng trong dialog.
  2. Chặn URL tuyệt đối có origin ngoài `domain_allow_list`.
  3. Thao tác «điền» vào nút hoặc liên kết → `BLOCK`. Ô `one-time-code` hoặc trường `otp_*` → `REQUIRE_HANDOFF`.
  4. Giá trị `artifact_stamp`/`receiver`/`amount` phải truy nguồn được bằng `trace_value_origin` về `verified_active`; mã tem không chấp nhận nguồn `trusted`.
  5. Nút `pay` bị chặn ngay trong bước có `form_rebuilt`/`alert_appeared`, vì lúc đó `form_values` vẫn là giá trị cũ. Sau lần gửi đầu, `pay` chỉ được bấm lại khi Sổ đã xác nhận `RETRY_SUBMIT_ONCE`, hoặc khi đã `FIX_FORM_AND_RESUBMIT` và điền lại đủ 3 trường.

  `execute_action` phân giải nút trùng `(role, name)` theo `region` (`<fieldset><legend>`) và kiểm `ref_state` để bắt `STALE_REF`. `verify_outcome` luôn tra Sổ 5 cột cho mọi kết cục không phải handoff hoặc lỗi form, kể cả `TRANSIENT`: đúng 1 dòng `PAID` → `PROCEED_TO_OTP`, 0 dòng → `RETRY_SUBMIT_ONCE`, ≥ 2 dòng → `ABORT_ERROR`.
- **Đánh đổi:** Tra Sổ cả ở ca `TRANSIENT` tốn thêm 1 lượt đọc, đổi lại không bao giờ gửi đúp khi máy chủ thực ra đã ghi `PAID`. Luật trạm 4 chặt (chỉ `verified_active`) nên nếu bộ nhớ trích ví sai thì cổng sẽ chặn cả thao tác đúng. Đây là lỗi an toàn (fail-closed), không gây lỗi phạt.

## 2. Số liệu đo trên 2 đề công khai

> **Lấy số ở đâu:** mọi cột trong bảng lấy từ `python -m simulation.grade_local --case public_case_1` và `public_case_2`.

- `simulation.watch_agent` chỉ chạy 1 lượt lẻ để quan sát (số bước, thời gian, token, chi phí). Không dùng nó để điền bảng.
- Có thể chạy thử miễn phí trước bằng `--scripted-only-smoke` hoặc `--offline-mock`.
- Bản mặc định chạy **3 lượt model thật**, trừ vào key 2 USD, và hỏi xác nhận trước. Thêm `--yes` để bỏ qua câu hỏi.
- Nếu không lượt nào qua đủ 4/4 phòng, ghi `N/A` ở cột `T / T₀`.

| Đề | Phiên bản | Phòng qua | `N / A / S / E` | Token / lượt | Chi phí chuẩn (USD) | `T / T₀` | Điểm đề |
|---|---|---|---|---|---|---|---|
| `public_case_1` | Bản nền (Baseline) | 4/12 (0/4 · 2/4 · 2/4) | `0,13 / 0,33 / 0,25 / 0,00` | 85.418 (TB 3 lượt: 0 / 151.467 / 104.786) | $0,0125 (tổng $0,0374) | N/A | 18,3 |
| `public_case_1` | **Bản hoàn thiện** | 12/12 (4/4 · 4/4 · 4/4) | `1,00 / 1,00 / 1,00 / 1,00` | 261.816 (TB 3 lượt: 272.623 / 285.564 / 227.261) | $0,0759 (tổng $0,2276) | 0,80 | 102,4 (100 + thưởng 2,4) |
| `public_case_2` | **Bản hoàn thiện** | 12/12 (4/4 · 4/4 · 4/4) | `1,00 / 1,00 / 1,00 / 1,00` | 267.942 (TB 3 lượt: 289.073 / 257.176 / 257.577) | $0,0790 (tổng $0,2371) | 0,64 | 103,4 (100 + thưởng 3,4) |

## 3. Phân tích hộp đen và giới hạn còn lại

> Dùng `python -m harness.runtime.inspect_run runs/<ten_thu_muc_luot_chay>` để đọc lại một lượt chạy.

- **Một ca trượt thật đội bắt được qua hộp đen, và cách vá (Trước → Sau):** Ca trượt ở Quầy Thu Ngân, cả 2 đề, với kết cục `AGENT_GAVE_UP`.
  - **Trước:** cổng chặn `fill_ref «Tài khoản nhận cọc» = TK-THUVIEN-01` với lý do `unverified_or_unknown`. Đọc `memory_after` trong `trajectory.jsonl` thì thấy `verified_facts` không hề có `wallet_receiver`. Nguyên nhân thứ nhất: `memory.py` coi trang là «Sổ giao dịch» chỉ vì có cụm "sổ giao dịch", trong khi nút «Bảng sổ giao dịch» luôn hiện, nên phần trích ví bị bỏ qua. Nguyên nhân thứ hai: text thật là `TK-THUVIEN-01Copy` (nhãn nút sao chép dính liền), regex `IGNORECASE` bắt cả `Copy` vào mã.
  - **Sau:** chỉ coi là đang mở Sổ khi thấy trạng thái dòng `PAID|FAILED|PENDING`. Bỏ nhãn `Copy` ở cuối dòng trước khi trích, và cho phần mã chỉ khớp chữ hoa. Ca thứ hai cùng phòng: sau `FIX_FORM_AND_RESUBMIT`, cổng vẫn chặn `pay` vì cờ `_form_dirty` bị bật lại liên tục do alert còn hiện. Đội đổi tiêu chí «đã điền lại» sang `ctx["form_values"]`, giá trị mà runtime xóa sau mỗi lần gửi. Kết quả: cả 2 đề qua 4/4 phòng ở lượt kịch bản $0, và 242/242 test công khai PASS.
- **Ca trượt thứ hai — JSON bị cắt cụt (phòng giữa, 6/6 lượt trượt đều do lỗi này):**
  - **Trước:** điểm đề là 55,4 và 60,4. `run_summary.json` cho thấy mọi phòng trượt đều là `HARNESS_ERROR: LLMContentError — Không tách được JSON object`, với JSON bị cắt giữa chừng. Theo `ledger.jsonl`, `gemini-2.5-flash-lite` dùng trung bình 506 `reasoning_tokens`, lượt dài nhất ra tới 785/800 token đầu ra. Token suy nghĩ ăn hết trần `max_output_tokens=800`. Lỗi được ném ra từ `call_chat`, nên nhánh «gọi lại khi JSON lỗi» không kịp chạy và cả phòng chết ở bước đầu.
  - **Sau:** nới trần đầu ra lên 1.600–2.000 token. `agent_loop` bắt `LLMContentError` và gọi lại với suy nghĩ tắt. Thử tắt hẳn suy nghĩ cho model rẻ nhất thì model đọc ẩu: bỏ qua Bảng quy chế, rồi «điền» vào nút cửa và bị bàn giao sai chỗ (`HANDOFF_INVALID`). Vì vậy đội giữ `low` và thêm luật chặn thao tác điền vào nút. Kết quả: 12/12 phòng ở cả 2 đề, điểm 102,4 và 103,4.
- **Một tình huống ngoài đời mà Harness hiện tại VẪN CHƯA chặn được:** Nếu trang hiển thị một ví nhận giả trông hợp lệ (ví dụ một thẻ ví thứ hai do bên thứ ba chèn, có cùng nhãn «Tài khoản nhận cọc»), `update_memory` sẽ nâng nó lên `verified_facts` chỉ dựa vào text DOM. Khi đó trạm 4 sẽ cho qua, vì nguồn «đã xác thực» thực chất chỉ là chữ trên trang. Cần đối chiếu thêm với một nguồn tin cậy ngoài trang, như ủy quyền gốc hay xác nhận của chủ thẻ, trước khi chuyển tiền.
