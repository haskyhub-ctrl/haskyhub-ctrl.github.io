"""Kiểm thử phần ghi dữ liệu kiểm soát chất lượng khảo sát (IP, thiết bị, thời gian làm bài, vị trí thiết bị).
Chạy: python tests/client_info_cases.py   (cần fastapi, sqlalchemy, pydantic, httpx; dùng CSDL SQLite tạm, không chạm CSDL thật)
Phải đạt 100%. Kiểm tra: lấy IP, chuẩn hóa giá trị lạ, ghi đúng vào phiếu, giá trị hỏng không làm lỗi phiếu, migration thêm cột.
"""
import os
import sys
import tempfile
from datetime import datetime, timedelta
from types import SimpleNamespace

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TMP = tempfile.mkdtemp(prefix="fras_test_")
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(TMP, "test.db").replace("\\", "/")
os.environ.setdefault("SECRET_KEY", "test-secret-key")

from sqlalchemy import inspect, text  # noqa: E402

import database  # noqa: E402

# Chốt an toàn: .env cục bộ có thể ghi đè DATABASE_URL, tuyệt đối không chạy kiểm thử trên CSDL thật
assert database.DATABASE_URL.startswith("sqlite") and TMP.replace("\\", "/") in database.DATABASE_URL, \
    "Từ chối chạy: DATABASE_URL không phải CSDL tạm của kiểm thử"

from utils import client_info  # noqa: E402

passed = failed = 0


def check(name, cond):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL:", name)


def req(headers=None, host="10.0.0.9"):
    return SimpleNamespace(headers={k.lower(): v for k, v in (headers or {}).items()}, client=SimpleNamespace(host=host))


# ---- 1. Lấy IP
check("X-Real-IP được ưu tiên", client_info.get_client_ip(req({"X-Real-IP": "1.2.3.4", "X-Forwarded-For": "9.9.9.9, 5.6.7.8"})) == "1.2.3.4")
check("XFF lấy phần tử cuối (do Nginx thêm), bỏ phần tử client tự gửi", client_info.get_client_ip(req({"X-Forwarded-For": "6.6.6.6, 5.6.7.8"})) == "5.6.7.8")
check("Không có header thì lấy địa chỉ kết nối", client_info.get_client_ip(req()) == "10.0.0.9")
check("Header rác thì rơi xuống địa chỉ kết nối", client_info.get_client_ip(req({"X-Real-IP": "<script>"})) == "10.0.0.9")
check("IPv6 được chấp nhận", client_info.get_client_ip(req({"X-Real-IP": "2001:db8::1"})) == "2001:db8::1")
check("Qua Cloudflare: lấy CF-Connecting-IP", client_info.get_client_ip(req({"X-Real-IP": "162.158.88.102", "CF-Connecting-IP": "113.161.5.9"})) == "113.161.5.9")
check("Qua Cloudflare IPv6: lấy CF-Connecting-IP", client_info.get_client_ip(req({"X-Real-IP": "2a06:98c0::1", "CF-Connecting-IP": "2001:ee0::5"})) == "2001:ee0::5")
check("Gọi thẳng không qua Cloudflare: bỏ CF-Connecting-IP giả", client_info.get_client_ip(req({"X-Real-IP": "1.2.3.4", "CF-Connecting-IP": "8.8.8.8"})) == "1.2.3.4")
check("Qua Cloudflare nhưng header rác: dùng IP kết nối", client_info.get_client_ip(req({"X-Real-IP": "104.22.224.60", "CF-Connecting-IP": "xx"})) == "104.22.224.60")
check("Không có gì thì None", client_info.get_client_ip(SimpleNamespace(headers={}, client=None)) is None)

# ---- 2. Chuẩn hóa
check("user agent bị cắt 300 ký tự", len(client_info.clean_user_agent("x" * 999)) == 300)
check("user agent rỗng thì None", client_info.clean_user_agent("   ") is None)
check("device_id hợp lệ", client_info.clean_device_id("0b9c8f3e-1111-4222-8333-123456789abc") == "0b9c8f3e-1111-4222-8333-123456789abc")
check("device_id lạ bị bỏ", client_info.clean_device_id("a b;DROP TABLE") is None and client_info.clean_device_id("x" * 80) is None)
now = datetime(2026, 12, 9, 12, 0, 0)
check("form_opened_at có Z đổi về UTC", client_info.clean_form_opened_at("2026-12-09T10:00:00.123Z", now) == datetime(2026, 12, 9, 10, 0, 0, 123000))
check("form_opened_at có múi giờ +07 đổi về UTC", client_info.clean_form_opened_at("2026-12-09T17:00:00+07:00", now) == datetime(2026, 12, 9, 10, 0, 0))
check("form_opened_at ở tương lai xa bị bỏ", client_info.clean_form_opened_at("2026-12-10T10:00:00Z", now) is None)
check("form_opened_at quá 7 ngày bị bỏ", client_info.clean_form_opened_at("2026-11-01T10:00:00Z", now) is None)
check("form_opened_at rác bị bỏ", client_info.clean_form_opened_at("hôm qua", now) is None)
check("active_seconds hợp lệ", client_info.clean_active_seconds(754.6) == 754)
check("active_seconds âm/rác/vô cực bị bỏ", all(client_info.clean_active_seconds(v) is None for v in (-1, "abc", float("inf"), 10**9, None)))
check("tọa độ trong khoảng", client_info.clean_coordinate("21.17", 90) == 21.17 and client_info.clean_coordinate(106.08, 180) == 106.08)
check("tọa độ ngoài khoảng/NaN bị bỏ", client_info.clean_coordinate(91, 90) is None and client_info.clean_coordinate(float("nan"), 180) is None)
check("sai số vị trí", client_info.clean_accuracy(25.5) == 25.5 and client_info.clean_accuracy(-3) is None)

# ---- 3. Schema: giá trị hỏng không làm lỗi phiếu
from schemas import AssessmentStart  # noqa: E402

bad = AssessmentStart(device_id="???", form_opened_at="không phải ngày", active_seconds="nhiều", device_lat="x", device_lng=500, device_accuracy=-1)
check("giá trị hỏng đều thành None, không ném lỗi", all(getattr(bad, f) is None for f in ("device_id", "form_opened_at", "active_seconds", "device_lat", "device_lng", "device_accuracy")))
half = AssessmentStart(device_lat=21.1, device_lng=None, device_accuracy=30)
check("thiếu một nửa cặp tọa độ thì bỏ cả cặp", half.device_lat is None and half.device_accuracy is None)
full = AssessmentStart(device_lat=21.1, device_lng=106.0, device_accuracy=30, active_seconds=300)
check("cặp tọa độ đủ thì giữ", full.device_lat == 21.1 and full.device_lng == 106.0 and full.device_accuracy == 30 and full.active_seconds == 300)
check("không gửi gì vẫn hợp lệ", AssessmentStart().device_id is None)

# ---- 4. Ghi vào phiếu qua API thật (SQLite tạm)
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import models  # noqa: E402
from routers import survey  # noqa: E402

database.Base.metadata.create_all(bind=database.engine)
app = FastAPI()
app.include_router(survey.router)
client = TestClient(app)


def last_assessment():
    db = database.SessionLocal()
    try:
        return db.query(models.Assessment).order_by(models.Assessment.created_at.desc()).first()
    finally:
        db.close()


opened = (datetime.utcnow() - timedelta(minutes=12)).isoformat() + "Z"
r = client.post("/api/survey/start", json={
    "facility_name": "Cơ sở thử", "facility_type": "office", "ward": "Phường A",
    "device_id": "abcd1234-ef56-7890-abcd-1234567890ab", "form_opened_at": opened, "active_seconds": 610,
    "device_lat": 21.2, "device_lng": 106.1, "device_accuracy": 18.0,
}, headers={"X-Real-IP": "203.0.113.7", "User-Agent": "Mozilla/5.0 (Test)"})
check("start trả 200", r.status_code == 200)
a = last_assessment()
check("ghi IP", a.client_ip == "203.0.113.7")
check("ghi user agent", a.user_agent == "Mozilla/5.0 (Test)")
check("ghi mã thiết bị", a.device_id == "abcd1234-ef56-7890-abcd-1234567890ab")
check("ghi thời gian thao tác", a.active_seconds == 610)
check("ghi lúc mở form", a.form_opened_at is not None and abs((datetime.utcnow() - a.form_opened_at).total_seconds() - 720) < 30)
check("ghi vị trí thiết bị", (a.device_lat, a.device_lng, a.device_accuracy) == (21.2, 106.1, 18.0))
check("vị trí thiết bị không đè tọa độ cơ sở", a.latitude is None and a.longitude is None)
check("phản hồi cho người dùng không lộ dữ liệu theo dõi", not any(k in r.json() for k in ("client_ip", "user_agent", "device_id", "device_lat", "active_seconds")))

r2 = client.post("/api/survey/start", json={
    "facility_name": "Cơ sở hỏng dữ liệu", "facility_type": "office", "device_id": "';--", "form_opened_at": "xxx",
    "active_seconds": -5, "device_lat": 999, "device_lng": "abc",
})
check("dữ liệu theo dõi hỏng vẫn tạo phiếu bình thường", r2.status_code == 200)
b = last_assessment()
check("phiếu hỏng dữ liệu: các cột theo dõi để trống", b.device_id is None and b.form_opened_at is None and b.active_seconds is None and b.device_lat is None)
check("địa chỉ kết nối không phải IP (TestClient dùng chuỗi 'testclient') thì không lưu rác", b.client_ip is None)

r3 = client.post("/api/survey/start", json={"facility_name": "Cơ sở cũ", "facility_type": "office"})
check("trình duyệt cũ (không gửi dữ liệu theo dõi) vẫn nộp được", r3.status_code == 200)

# ---- 5. Migration thêm cột vào bảng cũ trên CSDL đang chạy
legacy_db = os.path.join(TMP, "legacy.db").replace("\\", "/")
from sqlalchemy import create_engine  # noqa: E402

legacy = create_engine("sqlite:///" + legacy_db)
with legacy.begin() as conn:
    conn.execute(text("CREATE TABLE assessments (id VARCHAR(36) PRIMARY KEY, user_id VARCHAR(36), facility_name VARCHAR(200))"))
    conn.execute(text("CREATE TABLE users (id VARCHAR(36) PRIMARY KEY, email VARCHAR(200))"))
database.engine = legacy
database.DATABASE_URL = "sqlite:///" + legacy_db
database.migrate_db()
cols = {c["name"] for c in inspect(legacy).get_columns("assessments")}
need = {"client_ip", "user_agent", "device_id", "form_opened_at", "active_seconds", "device_lat", "device_lng", "device_accuracy"}
check("migration thêm đủ 8 cột vào bảng assessments cũ", need <= cols)
idx = {i["name"] for i in inspect(legacy).get_indexes("assessments")}
check("migration tạo chỉ mục client_ip và device_id", {"ix_assessments_client_ip", "ix_assessments_device_id"} <= idx)
database.migrate_db()
check("migration chạy lại lần hai không lỗi", True)

print(f"\nKết quả: {passed} đạt, {failed} lỗi")
sys.exit(1 if failed else 0)
