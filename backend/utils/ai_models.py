"""Nguồn duy nhất để chọn model AI cho mọi tác vụ đi qua router.

Toàn bộ tác vụ AI của FRAS (chatbot/RAG, phân tích, tổng hợp, phân tích ảnh) gọi
router OpenAI-compatible (Antigravity Proxy chạy cùng máy chủ). Tên model đọc từ
biến môi trường trong backend/.env, không ghi cứng ở từng nơi gọi:

    ROUTER_MODEL            model chính (mặc định gemini-4-hydrogen-medium)
    ROUTER_FAST_MODEL       model nhanh cho tác vụ cần phản hồi sớm (mặc định gemini-4-hydrogen-low)
    ROUTER_FALLBACK_MODELS  danh sách dự phòng, ngăn cách bằng dấu phẩy
"""
import os

DEFAULT_MODEL = "gemini-4-hydrogen-medium"
DEFAULT_FAST_MODEL = "gemini-4-hydrogen-low"
DEFAULT_FALLBACK_MODELS = ("gemini-4-hydrogen-high", "gemini-4-hydrogen-low")


def _clean(name: str) -> str:
    """Bỏ tiền tố "ag/" cũ của 9Router; proxy chỉ nhận tên model trần."""
    name = (name or "").strip()
    return name[3:] if name.startswith("ag/") else name


def primary_model() -> str:
    return _clean(os.getenv("ROUTER_MODEL", "")) or DEFAULT_MODEL


def router_model_chain(fast: bool = False) -> list[str]:
    """Danh sách model thử lần lượt: chính (hoặc nhanh) -> các model dự phòng, không trùng lặp."""
    head = (_clean(os.getenv("ROUTER_FAST_MODEL", "")) or DEFAULT_FAST_MODEL) if fast else primary_model()
    raw_fallbacks = os.getenv("ROUTER_FALLBACK_MODELS", "")
    fallbacks = [_clean(m) for m in raw_fallbacks.split(",")] if raw_fallbacks.strip() else list(DEFAULT_FALLBACK_MODELS)
    chain = [head, primary_model(), *fallbacks]
    return list(dict.fromkeys(m for m in chain if m))
