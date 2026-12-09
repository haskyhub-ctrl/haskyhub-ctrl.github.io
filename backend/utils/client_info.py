"""Thông tin thiết bị của người khảo sát, dùng để kiểm soát chất lượng khảo sát (IP, trình duyệt, thời gian làm bài, vị trí thiết bị).

Chỉ cán bộ quản trị xem được. Dữ liệu từ trình duyệt gửi lên không đáng tin tuyệt đối, nên mọi hàm ở đây
chuẩn hóa và bỏ giá trị lạ (trả về None) thay vì báo lỗi, để không bao giờ làm hỏng việc nộp phiếu.
"""
import ipaddress
import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

MAX_USER_AGENT_LEN = 300
MAX_ACTIVE_SECONDS = 7 * 24 * 3600          # một tuần: quá mức này coi như dữ liệu hỏng
MAX_FORM_AGE = timedelta(days=7)            # form mở quá 7 ngày trước thì bỏ
MAX_CLOCK_SKEW = timedelta(minutes=5)       # đồng hồ máy khách chạy trước máy chủ tối đa 5 phút
MAX_ACCURACY_M = 1_000_000
_DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def _valid_ip(value: Optional[str]) -> Optional[str]:
    try:
        return str(ipaddress.ip_address((value or "").strip()))
    except ValueError:
        return None


def get_client_ip(request) -> Optional[str]:
    """IP thật của người khảo sát phía sau Nginx.

    Nginx ghi đè X-Real-IP bằng địa chỉ kết nối thật nên đáng tin. Với X-Forwarded-For, phần tử cuối do
    Nginx thêm vào (đáng tin); các phần tử đứng trước là do máy khách tự gửi nên giả mạo được, không dùng.
    """
    candidates = [request.headers.get("x-real-ip")]
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        candidates.append(forwarded.split(",")[-1])
    candidates.append(request.client.host if request.client else None)
    for candidate in candidates:
        ip = _valid_ip(candidate)
        if ip:
            return ip
    return None


def clean_user_agent(value: Optional[str]) -> Optional[str]:
    return ((value or "").strip()[:MAX_USER_AGENT_LEN]) or None


def clean_device_id(value: Any) -> Optional[str]:
    text = str(value).strip() if value is not None else ""
    return text if _DEVICE_ID_RE.match(text) else None


def clean_form_opened_at(value: Any, now: Optional[datetime] = None) -> Optional[datetime]:
    """Đổi chuỗi ISO (có hoặc không có múi giờ) về giờ UTC không múi giờ; bỏ nếu vô lý."""
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    current = now or datetime.utcnow()
    if parsed > current + MAX_CLOCK_SKEW or parsed < current - MAX_FORM_AGE:
        return None
    return parsed


def clean_active_seconds(value: Any) -> Optional[int]:
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(seconds) or seconds < 0 or seconds > MAX_ACTIVE_SECONDS:
        return None
    return int(seconds)


def clean_coordinate(value: Any, limit: float) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and -limit <= number <= limit else None


def clean_accuracy(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and 0 <= number <= MAX_ACCURACY_M else None
