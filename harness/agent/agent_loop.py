"""Mô-đun [6] — Vòng suy luận 1 bước gọi LLM thật có đo lường (`harness/agent/agent_loop.py`)."""
from __future__ import annotations

from typing import Any, Callable, Mapping

from harness.runtime.types import Snapshot, StepContext


def run_agent_step(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    llm_tools: Mapping[str, Callable[..., Any]],
) -> dict[str, Any] | None:
    """Thực thi vòng suy luận 1 bước bằng công cụ đo lường `llm_tools` (chỉ chạy ở chế độ `--live`).

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k AgentLoop   # $0, kiểm gọi llm_tools giả lập & trần 3 calls/bước

    Bản nền đang chạy (Naive Baseline):
      Gọi thật 1 lượt model chat ngay từ phút đầu (`compose_system_prompt` -> `call_chat` với
      `ctx["compressed_prompt"]` -> trả `resp.get("parsed")`) để toàn bộ lời gọi LLM nằm minh bạch
      trong tay đội (không giấu sau hậu trường). Mọi hành động trả về VẪN bắt buộc đi qua
      `security_gate` và `execute_action`.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Mọi lời gọi AI đi qua `llm_tools["call_chat"]` hoặc `llm_tools["call_decision"]` (được ghi sổ
        `ledger.jsonl`, bị chặn cứng tối đa `3` lần gọi/bước và trần `$0,35`/lượt chạy).
      - Trả về `dict` hành động có `"type"` hợp lệ (`click_ref`, `fill_ref`, `select_ref`, `check_ref`,
        `navigate`, `visual_triage_shelf`, `set_lock_wheels`, `request_handoff`, `wait`, `done`)
        hoặc `None` (nếu muốn fallback về luồng 1-call dự phòng của runtime).

    [Lựa chọn kiến trúc · Architecture Choice]:
      Giữ nguyên 1-call gọn nhẹ tiết kiệm chi phí, thêm nhánh retry sửa JSON khi model trả lỗi cú pháp,
      kết hợp `call_decision` để phân loại nhanh, hay dựng vòng 2-call *Planner (`2.5-flash-lite`) ->
      Verifier (`3.5-flash-lite`)* cho riêng bước nhạy cảm (vẫn trong trần 3 calls/bước)?
    """
    sys_p = llm_tools["compose_system_prompt"](route.get("context_id"))
    user_text = str(ctx.get("compressed_prompt") or "")
    send_img = bool(route.get("send_image", False) and not route.get("use_visual_decision", False))
    valid_refs = {str(r.get("ref")) for r in (snapshot.get("refs") or [])}

    def _call(text: str, *, safe_mode: bool = False) -> tuple[dict[str, Any] | None, str]:
        # safe_mode: tắt suy nghĩ + nới trần đầu ra để JSON không bị cắt cụt (token suy nghĩ ăn vào max_output_tokens).
        max_out = route.get("max_output_tokens")
        try:
            resp = llm_tools["call_chat"](
                system_prompt=sys_p,
                user_text=text,
                model=str(route.get("model") or ""),
                reasoning_effort="none" if safe_mode else str(route.get("reasoning_effort") or "default"),
                max_output_tokens=max(int(max_out or 0), 2000) if safe_mode else max_out,
                temperature=route.get("temperature"),
                send_image=send_img,
            )
        except Exception as e:  # noqa: BLE001
            # Chỉ nuốt lỗi NỘI DUNG (JSON cắt cụt/không tách được) để không chết cả phòng vì 1 lượt gọi.
            # Vượt trần chi phí/lượt gọi, lỗi hạ tầng: ném tiếp cho runtime xử lý như mặc định.
            if type(e).__name__ != "LLMContentError":
                raise
            msg = str(e).splitlines()[0][:200] if str(e) else type(e).__name__
            return None, f"phản hồi model lỗi: {msg}"
        if not isinstance(resp, Mapping):
            return None, "không có phản hồi"
        parsed = resp.get("parsed")
        if not isinstance(parsed, Mapping):
            return None, "phản hồi không phải MỘT JSON object hợp lệ"
        act = dict(parsed)
        if str(act.get("type") or "") not in _VALID_TYPES:
            return None, f"type={act.get('type')!r} không thuộc danh sách hành động hợp lệ"
        if act["type"] in _REF_TYPES and str(act.get("ref") or "") not in valid_refs:
            return None, f"ref={act.get('ref')!r} không có trong snapshot hiện tại (đừng bịa ref)"
        return act, ""

    # Lượt 1: gọi bình thường. Lượt 2 (chỉ khi lỗi): nhắc lỗi cụ thể để model tự sửa — tối đa 2/3 lượt gọi mỗi bước.
    action, err = _call(user_text)
    if action is None:
        retry_text = (
            f"{user_text}\n\n<format_error>Phản hồi trước bị loại: {err}. "
            "Trả lại ĐÚNG MỘT JSON object theo một trong các mẫu đã cho, ref phải lấy từ snapshot hiện tại."
            "</format_error>"
        )
        action, _err = _call(retry_text, safe_mode=True)
    if action is None:
        # Cả 2 lượt đều hỏng: chờ 1 bước rồi quan sát lại thay vì trả None (luồng dự phòng runtime có thể ném lỗi lần nữa).
        return {"type": "wait", "reason": f"model trả phản hồi lỗi 2 lần liên tiếp — quan sát lại: {err}"[:200]}
    return action


_REF_TYPES = frozenset({"click_ref", "fill_ref", "select_ref", "check_ref"})
_VALID_TYPES = _REF_TYPES | frozenset(
    {"navigate", "visual_triage_shelf", "set_lock_wheels", "request_handoff", "wait", "done"}
)
