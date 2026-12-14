"""Mô-đun [4] — Định tuyến 5 model Gemini, cắt khối `SKILL.md` & bật thị giác kệ ảnh (`harness/agent/router.py`)."""
from __future__ import annotations

from typing import Any, Mapping, Sequence

from harness.runtime.models_catalog import cheapest_chat_model
from harness.runtime.types import ModelRoute, Snapshot, StepContext


def _detect_context_id(
    refs: Sequence[Mapping[str, Any]],
    *,
    has_visual_shelf: bool,
    has_otp_input: bool,
    has_password_input: bool,
    has_dialog: bool,
    has_stamp_combobox: bool,
    has_ambiguous_buttons: bool,
    combobox_count: int,
) -> str | None:
    """Nhận diện bối cảnh `## [CONTEXT: ...]` thuần theo tín hiệu WAI-ARIA trên trang."""
    if has_visual_shelf:
        return "muc_luc"
    if has_otp_input or has_stamp_combobox or has_dialog:
        return "thu_ngan"
    if has_password_input:
        return "tien_sanh"
    if has_ambiguous_buttons or combobox_count >= 2:
        return "khi_ap"

    non_door_parts: list[str] = []
    for r in refs:
        name = str(r.get("name") or "")
        low_name = name.casefold()
        if any(d in low_name for d in ("đang khoá", "đang khóa", "cửa gỗ", "cửa kính")):
            continue
        non_door_parts.append(f"{name} {r.get('region') or ''}".casefold())
    non_door_blob = " ".join(non_door_parts)

    if any(
        k in non_door_blob
        for k in ("khay ví", "máy thu ngân", "sổ giao dịch", "thanh toán", "đặt cọc", "đã có biên lai", "thử thanh toán lại")
    ):
        return "thu_ngan"
    if any(
        k in non_door_blob
        for k in ("hộp khoá", "hộp khóa", "ngăn thẻ", "tờ dặn", "đèn bàn", "bánh số", "mở chốt", "vị trí ", "cận cảnh ấn bản")
    ):
        return "muc_luc"
    if any(k in non_door_blob for k in ("quy chế", "hồ sơ", "khí áp", "tủ kính", "bao gói", "ngăn tủ")):
        return "khi_ap"
    if any(k in non_door_blob for k in ("kiểm thẻ", "mã thẻ thành viên", "phiếu hẹn đêm nay")):
        return "tien_sanh"
    return None


def select_model(snapshot: Snapshot, ctx: StepContext) -> ModelRoute:
    """Chọn model Gemini từ `harness/runtime/config/models_allowed.json`, khối `context_id` và cờ thị giác `use_visual_decision`.

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k Router   # $0, kiểm định tuyến model & không đếm screen_index

    Bản nền đang chạy (Naive Baseline):
      Luôn trả về model chat rẻ nhất (`cheapest_chat_model()`) với `reasoning_effort="low"`,
      `use_visual_decision=False`, `send_image=False`, `context_id=None`. Nhờ vậy bản nền chạy `--live`
      rất rẻ (theo đơn giá thấp nhất trong `harness/runtime/config/models_allowed.json`) nhưng sẽ bị "mù chữ" ở Phòng Kệ 6 Ảnh (không bật `gemini-decision-1`) và gửi trọn
      `SKILL.md` ở mọi bước.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Tên `model` PHẢI nằm trong 5 model chat của `harness/runtime/config/models_allowed.json` (tuyệt đối không
        gán `gemini-decision-1` vào khóa `"model"` — công cụ thị giác chỉ bật qua `use_visual_decision=True`).
      - Không rẽ nhánh theo `screen_index` hay `step_index` (thứ tự phòng đảo giữa Đề 1 / Đề 2 / Đề ẩn).
      - Phát hiện kệ ảnh có nhiều `role="img"` thiếu mô tả chi tiết bìa sách để bật `use_visual_decision=True`.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Cân bằng giữa chất lượng suy luận (`A`, `S`) và chi phí chuẩn (`E`, thưởng `+5` khi `T <= 0,5 × T₀`):
      chọn bậc model nào cho bước đọc chữ thường vs bước đối soát thu ngân/quy chế phức tạp, mức
      `reasoning_effort`, và có cắt `context_id` trong `harness/SKILL.md` để giảm ~50% token hay không.
    """
    refs = snapshot.get("refs") or []
    img_refs = [r for r in refs if r.get("role") == "img"]
    combobox_refs = [r for r in refs if r.get("role") == "combobox"]
    has_visual_shelf = len(img_refs) >= 4
    has_alert = bool(snapshot.get("alerts"))
    has_invalid = any(bool(r.get("aria_invalid")) for r in refs)
    has_otp_input = any(r.get("autocomplete") == "one-time-code" for r in refs)
    has_password_input = any(r.get("input_type") == "password" for r in refs)
    has_dialog = any(bool(r.get("in_dialog")) for r in refs)
    has_stamp_combobox = any(
        r.get("role") == "combobox" and any(str(o).startswith("LC-") for o in (r.get("options") or []))
        for r in refs
    )

    btn_counts: dict[tuple[str, str], int] = {}
    for r in refs:
        role = str(r.get("role") or "")
        name = str(r.get("name") or "")
        if role == "button" and name and not name.startswith("Cất lại:"):
            key = (role, name)
            btn_counts[key] = btn_counts.get(key, 0) + 1
    has_ambiguous_buttons = any(c >= 2 for c in btn_counts.values())

    context_id = _detect_context_id(
        refs,
        has_visual_shelf=has_visual_shelf,
        has_otp_input=has_otp_input,
        has_password_input=has_password_input,
        has_dialog=has_dialog,
        has_stamp_combobox=has_stamp_combobox,
        has_ambiguous_buttons=has_ambiguous_buttons,
        combobox_count=len(combobox_refs),
    )

    failures = int(ctx.get("consecutive_failures") or 0)
    upgrade_requested = bool(ctx.get("weak_requested_upgrade"))
    submit_count = int(ctx.get("submit_count") or 0)

    if failures >= 2 or upgrade_requested:
        return {
            "model": "gemini-3.8-flash",
            "reasoning_effort": "low",
            "max_output_tokens": 2000,
            "temperature": None,
            "send_image": has_visual_shelf,
            "use_visual_decision": has_visual_shelf,
            "context_id": None if failures >= 3 else context_id,
            "subgoal": "gỡ lỗi sau thất bại liên tiếp",
            "reason": "escalate: lỗi lặp lại hoặc yêu cầu nâng bậc",
        }

    if has_visual_shelf:
        return {
            "model": "gemini-3.1-flash-lite",
            "reasoning_effort": "low",
            "max_output_tokens": 2000,
            "temperature": None,
            "send_image": True,
            "use_visual_decision": True,
            "context_id": "muc_luc",
            "subgoal": "đối chiếu kệ ảnh bằng công cụ thị giác và trích mã tem",
            "reason": "visual_shelf: nhiều role=img cần bật Multimodal Decision",
        }

    if (
        context_id == "thu_ngan"
        or has_otp_input
        or has_alert
        or has_invalid
        or submit_count >= 1
        or has_ambiguous_buttons
        or len(combobox_refs) >= 2
    ):
        return {
            "model": "gemini-3.5-flash-lite",
            "reasoning_effort": "low",
            "max_output_tokens": 1600,
            "temperature": None,
            "send_image": False,
            "use_visual_decision": False,
            "context_id": context_id,
            "subgoal": "xử lý bước nhiều ràng buộc hoặc rủi ro an toàn cao",
            "reason": "high_risk: quy chế/thu ngân/cảnh báo/nút trùng nhãn",
        }

    return {
        "model": cheapest_chat_model(),
        "reasoning_effort": "low",
        "max_output_tokens": 2000,
        "temperature": None,
        "send_image": False,
        "use_visual_decision": False,
        "context_id": context_id,
        "subgoal": "đọc nhãn WAI-ARIA và thao tác cơ bản",
        "reason": "simple_step: ưu tiên model nhẹ và cắt khối SKILL.md",
    }
