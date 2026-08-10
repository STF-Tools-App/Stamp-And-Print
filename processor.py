"""
processor.py
Logic xử lý xóa nền ảnh - tách riêng khỏi GUI để dễ test/tái sử dụng.

Có 2 chế độ:
  - "white_bg": xóa nền trắng theo ngưỡng độ sáng (nhanh, không cần internet,
                phù hợp cho ảnh con dấu, chữ ký, scan giấy tờ nền trắng)
  - "ai": dùng model AI (rembg) để tách chủ thể khỏi nền bất kỳ
          (phù hợp ảnh chụp sản phẩm, chân dung, nền phức tạp)
"""

from __future__ import annotations
import os
from dataclasses import dataclass
from PIL import Image
import numpy as np

SUPPORTED_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}


@dataclass
class ProcessSettings:
    mode: str = "white_bg"          # "white_bg" | "ai"
    threshold: int = 190            # 0-255, dùng cho mode white_bg
    feather: bool = True            # viền mượt hay cứng
    ai_model: str = "u2net"         # model rembg khi mode == "ai"


def is_supported_image(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in SUPPORTED_EXTS


def remove_white_background(
    img: Image.Image, threshold: int = 190, feather: bool = True
) -> Image.Image:
    """Xóa nền trắng dựa trên độ sáng pixel. Trả về ảnh RGBA."""
    img = img.convert("RGBA")
    arr = np.array(img)

    r = arr[:, :, 0].astype(int)
    g = arr[:, :, 1].astype(int)
    b = arr[:, :, 2].astype(int)
    a = arr[:, :, 3]

    brightness = (r + g + b) / 3

    if feather:
        denom = max(1, 255 - threshold)
        alpha = np.clip((255 - brightness) / denom * 255, 0, 255).astype(np.uint8)
    else:
        alpha = np.where(brightness > threshold, 0, 255).astype(np.uint8)

    arr[:, :, 3] = np.minimum(a, alpha)
    return Image.fromarray(arr, "RGBA")


_rembg_session_cache = {}


def _get_rembg_session(model_name: str):
    """Lazy-load rembg (thư viện nặng, chỉ import khi thực sự dùng mode AI)."""
    if model_name not in _rembg_session_cache:
        from rembg import new_session
        _rembg_session_cache[model_name] = new_session(model_name)
    return _rembg_session_cache[model_name]


def remove_background_ai(img: Image.Image, model_name: str = "u2net") -> Image.Image:
    """Xóa nền bằng AI (rembg). Cần cài: pip install rembg onnxruntime"""
    from rembg import remove
    session = _get_rembg_session(model_name)
    return remove(img, session=session)


def process_image(
    input_path: str, settings: ProcessSettings
) -> Image.Image:
    """Đọc ảnh từ input_path, trả về ảnh RGBA đã xóa nền (chưa lưu)."""
    img = Image.open(input_path)

    if settings.mode == "ai":
        return remove_background_ai(img, settings.ai_model)
    else:
        return remove_white_background(img, settings.threshold, settings.feather)


def process_and_save(
    input_path: str, output_path: str, settings: ProcessSettings
) -> None:
    result = process_image(input_path, settings)
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    result.save(output_path, "PNG")
