"""
pdf_stamper.py
Đọc PDF, render trang thành ảnh xem trước, và chèn ảnh (con dấu/chữ ký) vào
1 vị trí cụ thể trên trang - giữ nguyên toàn bộ nội dung PDF gốc (text vẫn
là vector, không bị rasterize).

Dùng PyMuPDF (import pymupdf). Hệ tọa độ của PyMuPDF: gốc (0,0) ở góc trên-trái
trang, trục y hướng xuống - khớp với tọa độ ảnh raster nên không cần lật trục.
"""

from __future__ import annotations
from dataclasses import dataclass
from io import BytesIO

import pymupdf
from PIL import Image

from processor import ProcessSettings, process_image  # tái sử dụng logic xóa nền


@dataclass
class StampPlacement:
    page_index: int          # 0-based
    center_x_pt: float        # tọa độ tâm dấu, đơn vị point PDF (1pt = 1/72 inch)
    center_y_pt: float
    width_pt: float           # bề rộng dấu khi chèn, đơn vị point


def open_pdf(path: str) -> pymupdf.Document:
    return pymupdf.open(path)


def get_page_size_pt(doc: pymupdf.Document, page_index: int) -> tuple[float, float]:
    page = doc[page_index]
    return page.rect.width, page.rect.height


def render_page_preview(
    doc: pymupdf.Document, page_index: int, max_dim_px: int = 700
) -> Image.Image:
    """Render 1 trang PDF ra ảnh PIL (RGB) để hiển thị preview trong GUI."""
    page = doc[page_index]
    page_w, page_h = page.rect.width, page.rect.height

    # chọn dpi sao cho cạnh dài nhất không vượt quá max_dim_px
    longest_pt = max(page_w, page_h)
    dpi = max(50, min(300, int(max_dim_px / longest_pt * 72)))

    pix = page.get_pixmap(dpi=dpi)
    mode = "RGB" if pix.n < 4 else "RGBA"
    img = Image.frombytes(mode, (pix.width, pix.height), pix.samples)
    return img.convert("RGB")


def prepare_stamp_image(
    stamp_path: str, already_transparent: bool, remove_bg_settings: ProcessSettings | None
) -> Image.Image:
    """Trả về ảnh dấu dạng RGBA sẵn sàng để chèn.
    Nếu already_transparent=False, tự động xóa nền trắng theo remove_bg_settings.
    """
    if already_transparent:
        img = Image.open(stamp_path).convert("RGBA")
        return img
    settings = remove_bg_settings or ProcessSettings(mode="white_bg")
    return process_image(stamp_path, settings)


def stamp_page(
    doc: pymupdf.Document,
    placement: StampPlacement,
    stamp_img: Image.Image,
) -> None:
    """Chèn stamp_img (RGBA) vào doc tại vị trí placement. Mutates doc in-place."""
    page = doc[placement.page_index]

    w_img, h_img = stamp_img.size
    aspect = h_img / w_img
    width_pt = placement.width_pt
    height_pt = width_pt * aspect

    x0 = placement.center_x_pt - width_pt / 2
    y0 = placement.center_y_pt - height_pt / 2
    x1 = placement.center_x_pt + width_pt / 2
    y1 = placement.center_y_pt + height_pt / 2

    rect = pymupdf.Rect(x0, y0, x1, y1)

    buf = BytesIO()
    stamp_img.save(buf, format="PNG")
    buf.seek(0)

    page.insert_image(rect, stream=buf.read())


def save_pdf(doc: pymupdf.Document, output_path: str) -> None:
    doc.save(output_path)
