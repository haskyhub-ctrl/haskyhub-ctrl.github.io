"""
Cấu hình model dùng qua router OpenAI-compatible.

Toàn bộ tác vụ AI của FRAS (chatbot/RAG, phân tích, tổng hợp, phân tích ảnh) gọi
Antigravity Proxy chạy cùng máy chủ (cổng 8082), model mặc định là Gemini 4 Hydrogen.
Đổi model không cần sửa mã, đặt trong backend/.env:

    ROUTER_MODEL            model chính (mặc định gemini-4-hydrogen-medium)
    ROUTER_FAST_MODEL       model cho tác vụ cần phản hồi sớm (mặc định gemini-4-hydrogen-low)
    ROUTER_FALLBACK_MODELS  danh sách dự phòng, cách nhau bằng dấu phẩy
"""
import os

DEFAULT_ROUTER_MODEL = "gemini-4-hydrogen-medium"
DEFAULT_FAST_MODEL = "gemini-4-hydrogen-low"
# Dự phòng khi không đặt ROUTER_FALLBACK_MODELS
DEFAULT_FALLBACK_MODELS = ["gemini-4-hydrogen-high", "gemini-4-hydrogen-low"]


def _is_locked(model: str) -> bool:
    # Model Antigravity qua 9Router ("ag/...") đi qua tài khoản đã bị khóa, bỏ qua để không tốn thời gian chờ lỗi.
    return model.startswith("ag/")


def get_router_model() -> str:
    model = (os.getenv("ROUTER_MODEL") or "").strip()
    if not model or _is_locked(model):
        return DEFAULT_ROUTER_MODEL
    return model


def get_router_fast_model() -> str:
    model = (os.getenv("ROUTER_FAST_MODEL") or "").strip()
    if model and not _is_locked(model):
        return model
    # Thiếu ROUTER_FAST_MODEL: chỉ dùng bản -low mặc định khi đang chạy model mặc định,
    # còn đã đặt ROUTER_MODEL (router khác) thì dùng luôn model đó để không tốn một lượt thử lỗi.
    primary = get_router_model()
    return DEFAULT_FAST_MODEL if primary == DEFAULT_ROUTER_MODEL else primary


def get_router_models(fast: bool = False) -> list:
    """Danh sách model thử lần lượt: model nhanh (nếu fast) hoặc ROUTER_MODEL trước, rồi ROUTER_FALLBACK_MODELS."""
    models = [get_router_fast_model()] if fast else []
    primary = get_router_model()
    if primary not in models:
        models.append(primary)
    raw = os.getenv("ROUTER_FALLBACK_MODELS")
    fallbacks = raw.split(",") if raw is not None else DEFAULT_FALLBACK_MODELS
    for m in fallbacks:
        m = m.strip()
        if m and not _is_locked(m) and m not in models:
            models.append(m)
    return models
