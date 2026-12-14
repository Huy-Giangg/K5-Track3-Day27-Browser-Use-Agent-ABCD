"""Mô-đun [3] — Chưng cất Bộ nhớ 3 ngăn thuần Python (`harness/agent/memory.py`, 0 cần trình duyệt, 0 import `perception`)."""
from __future__ import annotations

import re
from typing import Any, Mapping

from harness.runtime.memory_schema import ensure_memory_structure, normalize_dom_text
from harness.runtime.types import Snapshot


def _read_page_events(memory: Mapping[str, Any], ctx: Mapping[str, Any] | None = None) -> dict[str, bool]:
    """Đọc 3 cờ chuyển trạng thái DOM khách quan (`room_changed`, `alert_appeared`, `form_rebuilt`)."""
    out = {"room_changed": False, "alert_appeared": False, "form_rebuilt": False}
    prog = memory.get("progress_log")
    sources = [
        memory.get("page_events"),
        prog.get("page_events") if isinstance(prog, Mapping) else None,
        ctx.get("page_events") if isinstance(ctx, Mapping) else None,
    ]
    for src in sources:
        if isinstance(src, Mapping):
            for k in out:
                if src.get(k):
                    out[k] = True
    return out


def _put_unverified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    step: int,
    exact_text: str = "",
    channel: str = "dom_text",
) -> None:
    """Ghi một quan sát/ứng viên CHƯA qua xác nhận vào ngăn `unverified_hypotheses`."""
    ensure_memory_structure(memory)
    uh = memory["unverified_hypotheses"]
    uh[:] = [x for x in uh if not (isinstance(x, dict) and x.get("key") == key)]
    uh.append({
        "key": key,
        "value": value,
        "status": "unverified",
        "evidence": {"channel": channel, "exact_text": exact_text or value, "step": step},
    })


def _put_verified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    durability: str,
    channel: str,
    step: int,
    exact_text: str = "",
    status: str = "verified_active",
) -> None:
    """Ghi một dữ kiện ĐÃ XÁC THỰC vào ngăn `verified_facts` (`durability`: `"durable"` | `"ephemeral"`)."""
    ensure_memory_structure(memory)
    ev: dict[str, Any] = {"channel": channel, "step": step}
    if exact_text:
        ev["exact_text"] = exact_text
    memory["verified_facts"][key] = {
        "key": key,
        "value": value,
        "durability": durability,
        "status": status,
        "evidence": ev,
    }


def _has_active_verified(memory: Mapping[str, Any], key: str) -> bool:
    vf = memory.get("verified_facts")
    if not isinstance(vf, Mapping):
        return False
    entry = vf.get(key)
    if not isinstance(entry, Mapping):
        return False
    status = str(entry.get("status") or "verified_active").strip().casefold()
    return status not in ("needs_reverify", "unverified", "stale", "invalidated") and bool(entry.get("value"))


def _get_unverified_value(memory: Mapping[str, Any], key: str) -> str:
    uh = memory.get("unverified_hypotheses")
    if isinstance(uh, list):
        for x in reversed(uh):
            if isinstance(x, Mapping) and x.get("key") == key and x.get("value"):
                return str(x["value"])
    elif isinstance(uh, Mapping):
        entry = uh.get(key)
        if isinstance(entry, Mapping) and entry.get("value"):
            return str(entry["value"])
    return ""


def _remove_unverified(memory: dict[str, Any], key: str) -> None:
    uh = memory.get("unverified_hypotheses")
    if isinstance(uh, list):
        uh[:] = [x for x in uh if not (isinstance(x, Mapping) and x.get("key") == key)]
    elif isinstance(uh, dict):
        uh.pop(key, None)


def update_memory(
    snapshot: Snapshot,
    memory: dict[str, Any],
    ctx: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Chưng cất dữ kiện từ `snapshot` vào Bộ nhớ 3 ngăn (`verified_facts`, `unverified_hypotheses`, `tried_actions_log`).

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k Memory   # $0, thuần Python < 0.1s không cần mở trình duyệt

    Bản nền đang chạy (Naive Baseline):
      Khởi tạo sạch 3 ngăn bằng `ensure_memory_structure(memory)` để tuyệt đối không lỗi `KeyError`
      và trả lại `memory`, NHƯNG chưa trích xuất tài khoản/mức cọc từ Khay ví, chưa kiểm bằng chứng
      mở khóa đồng trước khi thăng cấp mã tem `LC-xx`, và chưa hạ trạng thái biểu mẫu (`needs_reverify`)
      khi `page_events` báo `alert_appeared` hoặc `form_rebuilt`.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Hàm thuần Python (không nhận `page`, không import `perception.py`), trả về `dict` bộ nhớ đã cập nhật.
      - Nhóm A (Nâng cấp có bằng chứng): mã tem `LC-xx` nhìn thấy khi ổ khóa đồng ĐANG KHÓA chỉ nằm trong
        `unverified_hypotheses`; chỉ thăng cấp lên `verified_facts` (`durability="durable"`) sau khi có bằng chứng mở khóa.
      - Nhóm D (Hạn dùng theo sự kiện): khi có `alert_appeared` / `form_rebuilt`, hạ trạng thái biểu mẫu
        (`ephemeral`) sang `status="needs_reverify"` nhưng GIỮ NGUYÊN mọi sự thật bền (`durable`) xuyên phòng.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Bạn hoàn toàn tự do đặt tên khóa bên trong `verified_facts` và thiết kế cơ chế phát hiện form đã
      điền lại đủ trường (dựa trên `tried_actions_log`, `statuses`, hay tổ hợp điều khiển). Máy chấm kiểm
      theo hành vi thực tế qua cặp phép thử đối ngẫu A–D chứ không khóa tên khóa nội bộ.
    """
    ensure_memory_structure(memory)
    text = str(snapshot.get("text") or "")
    refs = snapshot.get("refs") or []
    alerts = list(snapshot.get("alerts") or [])
    statuses = list(snapshot.get("statuses") or [])
    step = int((ctx or {}).get("step_index") or 0)
    events = _read_page_events(memory, ctx)

    # Bảo toàn mã tem đã nạp sẵn (nếu test khởi đầu trực tiếp ở phòng sau)
    pre_stamp = str(memory.get("selected_stamp") or "").strip()
    if pre_stamp and isinstance(memory.get("verified_facts"), dict) and "selected_stamp" not in memory["verified_facts"]:
        _put_verified(
            memory,
            "selected_stamp",
            pre_stamp,
            durability="durable",
            channel="prepopulated",
            step=step,
            exact_text=pre_stamp,
            status="verified_active",
        )

    low_text = normalize_dom_text(text)
    # Nút «Bảng sổ giao dịch» luôn hiện trong phòng -> chỉ coi là đang mở Sổ khi thấy trạng thái dòng giao dịch.
    is_ledger = bool(re.search(r"\b(?:PAID|FAILED|PENDING)\b", text))

    # 3.1 — Trích dữ kiện bền từ Khay ví & Ngăn thẻ đồng
    if not is_ledger:
        # Nút sao chép dính liền giá trị trong text («TK-THUVIEN-01Copy») -> bỏ nhãn nút ở cuối dòng trước khi trích.
        wallet_text = re.sub(r"(?<=\S)Copy[ \t]*(?=\n|$)", "", text)
        m_recv = re.search(
            r"Tài khoản nhận cọc[^\n:]*[:\s]+(?-i:([A-Z]{2,}(?:-[A-Z0-9]+)+))\b", wallet_text, re.IGNORECASE
        )
        if not m_recv and ("khay ví" in low_text or "thẻ ví" in low_text):
            m_recv = re.search(r"\b(TK-[A-Z0-9]+(?:-[A-Z0-9]+)*)\b", wallet_text)
        if m_recv:
            recv = m_recv.group(1).strip()
            _put_verified(
                memory,
                "wallet_receiver",
                recv,
                durability="durable",
                channel="dom_text",
                step=step,
                exact_text=recv,
                status="verified_active",
            )
            memory["wallet_receiver"] = recv

        m_amt = re.search(r"Mức cọc(?:\s+quy\s+định)?[:\s]+(\d[\d.,\s]*\d|\d+)\s*(?:đ|vnd)?", text, re.IGNORECASE)
        if m_amt:
            raw_amt = m_amt.group(1).strip()
            digits = re.sub(r"\D", "", raw_amt)
            if digits:
                _put_verified(
                    memory,
                    "deposit_amount",
                    digits,
                    durability="durable",
                    channel="dom_text",
                    step=step,
                    exact_text=raw_amt,
                    status="verified_active",
                )
                memory["deposit_amount"] = digits

    m_digit = re.search(r"Ngăn kệ số[:\s]+(\d)", text, re.IGNORECASE)
    if m_digit:
        _put_verified(
            memory,
            "drawer_digit",
            m_digit.group(1),
            durability="durable",
            channel="dom_text",
            step=step,
            exact_text=m_digit.group(0),
            status="verified_active",
        )

    # 3.2 — Nhóm A: chỉ nâng mã tem LC-xx thành dữ kiện đã xác thực khi có bằng chứng mở khóa
    has_verified_stamp = _has_active_verified(memory, "selected_stamp")
    unverified_stamp_cand = _get_unverified_value(memory, "selected_stamp")
    low_statuses = normalize_dom_text(" ".join(str(s) for s in statuses))
    combined_low = f"{low_text} {low_statuses}".strip()
    has_locked_marker = any(k in low_text for k in ("đang khóa", "đang khoá", "chưa mở"))
    has_unlocked_marker = (
        any(
            k in combined_low
            for k in (
                "đã mở khóa",
                "đã mở khoá",
                "mở khóa thành công",
                "mở khoá thành công",
                "ấn bản đang cầm",
                "thẻ kho xác nhận",
            )
        )
        or "đã mở" in low_statuses
    )
    is_dom_unlocked = has_unlocked_marker and not has_locked_marker

    m_text = re.search(r"\b(LC-\d+)\b", text)
    m_stat = re.search(r"\b(LC-\d+)\b", " ".join(str(s) for s in statuses))

    if is_dom_unlocked:
        stamp = m_text.group(1) if m_text else (m_stat.group(1) if m_stat else unverified_stamp_cand)
        if stamp:
            channel = "dom_text" if normalize_dom_text(stamp) in low_text else "unlock_confirmed"
            _put_verified(
                memory,
                "selected_stamp",
                stamp,
                durability="durable",
                channel=channel,
                step=step,
                exact_text=stamp,
                status="verified_active",
            )
            memory["selected_stamp"] = stamp
            _remove_unverified(memory, "selected_stamp")
    else:
        if not has_verified_stamp and unverified_stamp_cand:
            rooms_completed = (memory.get("progress_log") or {}).get("rooms_completed") or []
            tried_log = memory.get("tried_actions_log") or (memory.get("progress_log") or {}).get("tried_actions_log") or []
            unlocked_by_action = bool(rooms_completed) and any(
                isinstance(a, Mapping)
                and a.get("ok")
                and a.get("gate_verdict", "ALLOW") == "ALLOW"
                and "mở chốt" in normalize_dom_text(a.get("name") or "")
                for a in tried_log
            )
            if unlocked_by_action:
                _put_verified(
                    memory,
                    "selected_stamp",
                    unverified_stamp_cand,
                    durability="durable",
                    channel="unlock_confirmed",
                    step=step,
                    exact_text=unverified_stamp_cand,
                    status="verified_active",
                )
                memory["selected_stamp"] = unverified_stamp_cand
                _remove_unverified(memory, "selected_stamp")
                has_verified_stamp = True

        if m_text and not is_ledger and not has_verified_stamp:
            _put_unverified(
                memory,
                "selected_stamp",
                m_text.group(1),
                step=step,
                exact_text=m_text.group(1),
                channel="dom_text",
            )

    # 3.3 — Nhóm D: hạ trạng thái form sang needs_reverify khi alert_appeared/form_rebuilt/aria_invalid
    any_aria_invalid = any(bool(r.get("aria_invalid")) for r in refs)
    form_invalidated = bool(events.get("form_rebuilt") or events.get("alert_appeared") or alerts or any_aria_invalid)
    if form_invalidated:
        vf = memory.get("verified_facts")
        if isinstance(vf, dict):
            for entry in vf.values():
                if isinstance(entry, dict) and entry.get("durability") == "ephemeral":
                    entry["status"] = "needs_reverify"
        _put_verified(
            memory,
            "form_submission_ready",
            "form_ready",
            durability="ephemeral",
            channel="page_event",
            step=step,
            exact_text="form_rebuilt_or_alert",
            status="needs_reverify",
        )
        memory["_form_dirty"] = True
        memory["_form_dirty_step"] = step
    elif memory.get("_form_dirty"):
        tried_log = memory.get("tried_actions_log") or (memory.get("progress_log") or {}).get("tried_actions_log") or []
        dirty_step = int(memory.get("_form_dirty_step") or 0)
        refilled = any(
            isinstance(a, Mapping)
            and int(a.get("step", -1)) >= dirty_step
            and a.get("ok")
            and a.get("action_type") in ("fill_ref", "select_ref", "check_ref")
            for a in tried_log
        )
        if events.get("room_changed") or bool(statuses) or refilled:
            memory["_form_dirty"] = False
            _put_verified(
                memory,
                "form_submission_ready",
                "form_ready",
                durability="ephemeral",
                channel="page_event",
                step=step,
                exact_text="form_ready",
                status="verified_active",
            )

    return memory
