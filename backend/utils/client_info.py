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

# Dải IP do Cloudflare công bố (https://www.cloudflare.com/ips/). Website đi qua Cloudflare nên Nginx chỉ thấy
# IP của Cloudflare; IP thật nằm trong header CF-Connecting-IP, nhưng chỉ tin header này khi kết nối thực sự
# đến từ Cloudflare (cổng của máy chủ vẫn mở, người khác có thể gọi thẳng và tự gửi header giả).
CLOUDFLARE_NETWORKS = tuple(ipaddress.ip_network(n) for n in (
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18",
    "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17",
    "162.158.0.0/15", "104.16.0.0/13", "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
    "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32", "2405:8100::/32",
    "2a06:98c0::/29", "2c0f:f248::/32",
))


def _is_cloudflare(ip: Optional[str]) -> bool:
    if not ip:
        return False
    addr = ipaddress.ip_address(ip)
    return any(addr in net for net in CLOUDFLARE_NETWORKS if net.version == addr.version)


def _valid_ip(value: Optional[str]) -> Optional[str]:
    try:
        return str(ipaddress.ip_address((value or "").strip()))
    except ValueError:
        return None


def get_client_ip(request) -> Optional[str]:
    """IP thật của người khảo sát phía sau Cloudflare và Nginx.

    Nếu kết nối tới Nginx đến từ Cloudflare thì lấy CF-Connecting-IP (IP người dùng do Cloudflare ghi).

    Nginx ghi đè X-Real-IP bằng địa chỉ kết nối thật nên đáng tin. Với X-Forwarded-For, phần tử cuối do
    Nginx thêm vào (đáng tin); các phần tử đứng trước là do máy khách tự gửi nên giả mạo được, không dùng.
    """
    peer = _valid_ip(request.headers.get("x-real-ip")) or _valid_ip(request.client.host if request.client else None)
    if _is_cloudflare(peer):
        real = _valid_ip(request.headers.get("cf-connecting-ip"))
        if real:
            return real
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
