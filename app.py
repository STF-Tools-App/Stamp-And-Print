"""
app.py
Tool xử lý ảnh/PDF cho chứng từ - GUI CustomTkinter.

Tab 1: Xóa phông ảnh (nền trắng / AI) - xử lý hàng loạt.
Tab 2: Đóng dấu vào PDF - đọc PDF, chèn ảnh dấu (tự xóa nền nếu cần)
       vào đúng vị trí người dùng chọn, lưu file PDF mới (giữ nguyên
       nội dung gốc, không rasterize).

Chạy:
    python app.py

Đóng gói .exe:
    pyinstaller --noconsole --onefile --name "ToolChungTu" app.py
"""

import os
import json
import threading
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image, ImageTk

from processor import (
    ProcessSettings,
    process_and_save,
    process_image,
    is_supported_image,
    SUPPORTED_EXTS,
)
import pdf_stamper

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".tool_chungtu_config.json")

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")


def load_config() -> dict:
    default = {
        "output_dir": "",
        "threshold": 190,
        "feather": True,
        "mode": "white_bg",
        "stamp_width_pt": 120,
    }
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                default.update(json.load(f))
        except Exception:
            pass
    return default


def save_config(cfg: dict) -> None:
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


class FileRow(ctk.CTkFrame):
    def __init__(self, master, filepath: str, on_select, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.filepath = filepath
        self.on_select = on_select
        self.status = "Chờ xử lý"

        self.thumb_label = ctk.CTkLabel(self, text="", width=40, height=40)
        self.thumb_label.grid(row=0, column=0, padx=(4, 8), pady=4)
        self._load_thumb()

        name = os.path.basename(filepath)
        self.name_label = ctk.CTkLabel(self, text=name, anchor="w", font=ctk.CTkFont(size=12))
        self.name_label.grid(row=0, column=1, sticky="w")

        self.status_label = ctk.CTkLabel(
            self, text=self.status, anchor="e", text_color="gray", font=ctk.CTkFont(size=11)
        )
        self.status_label.grid(row=0, column=2, padx=8)

        self.grid_columnconfigure(1, weight=1)
        for widget in (self, self.thumb_label, self.name_label):
            widget.bind("<Button-1>", lambda e: self.on_select(self))

    def _load_thumb(self):
        try:
            img = Image.open(self.filepath)
            img.thumbnail((40, 40))
            ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
            self.thumb_label.configure(image=ctk_img, text="")
            self.thumb_label.image = ctk_img
        except Exception:
            self.thumb_label.configure(text="?")

    def set_status(self, text: str, color: str = "gray"):
        self.status = text
        self.status_label.configure(text=text, text_color=color)


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Tool Chứng Từ - Xóa Phông & Đóng Dấu PDF")
        self.geometry("1080x680")
        self.minsize(920, 600)

        self.cfg = load_config()

        self.tabview = ctk.CTkTabview(self)
        self.tabview.pack(fill="both", expand=True, padx=8, pady=8)
        self.tab_bg = self.tabview.add("🖼 Xóa phông ảnh")
        self.tab_pdf = self.tabview.add("📄 Đóng dấu vào PDF")

        self.file_rows: list = []
        self.selected_row = None

        self.pdf_doc = None
        self.pdf_path = None
        self.current_page_index = 0
        self.page_count = 0
        self.page_size_pt = (595.0, 842.0)
        self.canvas_base_img = None
        self.canvas_photo = None
        self.canvas_scale_pt_per_px = 1.0

        self.stamp_path = None
        self.stamp_pil_ready = None
        self.stamp_center_pdf = None
        self.stamp_width_pt = self.cfg.get("stamp_width_pt", 120)

        self._build_tab_bg(self.tab_bg)
        self._build_tab_pdf(self.tab_pdf)

    # =====================================================================
    # TAB 1: XOA PHONG ANH
    # =====================================================================
    def _build_tab_bg(self, tab):
        tab.grid_columnconfigure(0, weight=0, minsize=280)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        sidebar = ctk.CTkFrame(tab, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        sidebar.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(sidebar, text="📂 Danh sách ảnh", font=ctk.CTkFont(size=16, weight="bold")).grid(
            row=0, column=0, padx=12, pady=(16, 8), sticky="w"
        )

        btn_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        btn_frame.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="ew")
        btn_frame.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkButton(btn_frame, text="+ Thêm ảnh", command=self.add_files).grid(
            row=0, column=0, padx=(0, 4), sticky="ew"
        )
        ctk.CTkButton(btn_frame, text="+ Thêm thư mục", command=self.add_folder).grid(
            row=0, column=1, padx=(4, 0), sticky="ew"
        )
        ctk.CTkButton(
            btn_frame, text="🗑 Xóa hết", fg_color="gray30", hover_color="gray20",
            command=self.clear_files,
        ).grid(row=1, column=0, columnspan=2, pady=(6, 0), sticky="ew")

        self.file_list_frame = ctk.CTkScrollableFrame(sidebar, label_text="")
        self.file_list_frame.grid(row=2, column=0, padx=12, pady=8, sticky="nsew")
        self.file_list_frame.grid_columnconfigure(0, weight=1)

        self.count_label = ctk.CTkLabel(sidebar, text="0 ảnh", text_color="gray", font=ctk.CTkFont(size=11))
        self.count_label.grid(row=3, column=0, padx=12, pady=(0, 12), sticky="w")

        main = ctk.CTkFrame(tab, corner_radius=0, fg_color="transparent")
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_rowconfigure(0, weight=1)
        main.grid_columnconfigure(0, weight=1)

        preview_frame = ctk.CTkFrame(main)
        preview_frame.grid(row=0, column=0, sticky="nsew", pady=(0, 12))
        preview_frame.grid_columnconfigure((0, 1), weight=1)
        preview_frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(preview_frame, text="Ảnh gốc", font=ctk.CTkFont(size=13, weight="bold")).grid(
            row=0, column=0, pady=(10, 4)
        )
        ctk.CTkLabel(
            preview_frame, text="Sau khi xóa nền (xem trước)", font=ctk.CTkFont(size=13, weight="bold")
        ).grid(row=0, column=1, pady=(10, 4))

        self.before_label = ctk.CTkLabel(
            preview_frame, text="Chọn 1 ảnh ở danh sách bên trái\nđể xem trước", text_color="gray"
        )
        self.before_label.grid(row=1, column=0, padx=10, pady=10, sticky="nsew")

        self.after_container = ctk.CTkFrame(preview_frame, fg_color="#3a3a3a")
        self.after_container.grid(row=1, column=1, padx=10, pady=10, sticky="nsew")
        self.after_label = ctk.CTkLabel(self.after_container, text="—", text_color="gray")
        self.after_label.place(relx=0.5, rely=0.5, anchor="center")

        controls = ctk.CTkFrame(main)
        controls.grid(row=1, column=0, sticky="ew")
        controls.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(controls, text="Chế độ:").grid(row=0, column=0, padx=(16, 8), pady=(14, 6), sticky="w")
        self.mode_var = ctk.StringVar(
            value="Nền trắng (dấu / chữ ký / scan)" if self.cfg["mode"] == "white_bg" else "AI - ảnh bất kỳ (rembg)"
        )
        self.mode_menu = ctk.CTkOptionMenu(
            controls,
            values=["Nền trắng (dấu / chữ ký / scan)", "AI - ảnh bất kỳ (rembg)"],
            variable=self.mode_var,
            command=self._on_mode_change,
        )
        self.mode_menu.grid(row=0, column=1, padx=8, pady=(14, 6), sticky="w")

        self.threshold_label = ctk.CTkLabel(controls, text=f"Ngưỡng trắng: {self.cfg['threshold']}")
        self.threshold_label.grid(row=1, column=0, padx=(16, 8), pady=6, sticky="w")
        self.threshold_slider = ctk.CTkSlider(
            controls, from_=100, to=250, number_of_steps=150, command=self._on_threshold_change
        )
        self.threshold_slider.set(self.cfg["threshold"])
        self.threshold_slider.grid(row=1, column=1, padx=8, pady=6, sticky="ew")

        self.feather_var = ctk.BooleanVar(value=self.cfg["feather"])
        self.feather_check = ctk.CTkCheckBox(
            controls, text="Viền mượt (feather)", variable=self.feather_var, command=self._on_setting_change
        )
        self.feather_check.grid(row=2, column=1, padx=8, pady=(0, 10), sticky="w")

        ctk.CTkLabel(controls, text="Thư mục lưu:").grid(row=3, column=0, padx=(16, 8), pady=6, sticky="w")
        out_frame = ctk.CTkFrame(controls, fg_color="transparent")
        out_frame.grid(row=3, column=1, padx=8, pady=6, sticky="ew")
        out_frame.grid_columnconfigure(0, weight=1)
        self.output_dir_entry = ctk.CTkEntry(
            out_frame, placeholder_text="(mặc định: cùng thư mục ảnh gốc, thêm _transparent)"
        )
        self.output_dir_entry.grid(row=0, column=0, sticky="ew")
        if self.cfg.get("output_dir"):
            self.output_dir_entry.insert(0, self.cfg["output_dir"])
        ctk.CTkButton(out_frame, text="Chọn...", width=70, command=self._choose_output_dir).grid(
            row=0, column=1, padx=(6, 0)
        )

        self.process_btn = ctk.CTkButton(
            controls, text="▶ Xử lý tất cả", height=40, font=ctk.CTkFont(size=14, weight="bold"),
            command=self.process_all,
        )
        self.process_btn.grid(row=4, column=0, columnspan=2, padx=16, pady=(14, 6), sticky="ew")

        self.progress_bar = ctk.CTkProgressBar(controls)
        self.progress_bar.set(0)
        self.progress_bar.grid(row=5, column=0, columnspan=2, padx=16, pady=(0, 6), sticky="ew")

        self.status_label = ctk.CTkLabel(controls, text="", text_color="gray")
        self.status_label.grid(row=6, column=0, columnspan=2, padx=16, pady=(0, 14), sticky="w")

        self._on_mode_change(self.mode_var.get())

    def add_files(self):
        paths = filedialog.askopenfilenames(
            title="Chọn ảnh",
            filetypes=[("Ảnh", " ".join(f"*{ext}" for ext in SUPPORTED_EXTS)), ("Tất cả", "*.*")],
        )
        for p in paths:
            self._add_file_row(p)
        self._update_count()

    def add_folder(self):
        folder = filedialog.askdirectory(title="Chọn thư mục chứa ảnh")
        if not folder:
            return
        for fname in sorted(os.listdir(folder)):
            fpath = os.path.join(folder, fname)
            if os.path.isfile(fpath) and is_supported_image(fpath):
                self._add_file_row(fpath)
        self._update_count()

    def _add_file_row(self, filepath: str):
        if any(r.filepath == filepath for r in self.file_rows):
            return
        row = FileRow(self.file_list_frame, filepath, self._select_row)
        row.grid(row=len(self.file_rows), column=0, sticky="ew", pady=2)
        self.file_rows.append(row)

    def clear_files(self):
        for row in self.file_rows:
            row.destroy()
        self.file_rows.clear()
        self.selected_row = None
        self.before_label.configure(image=None, text="Chọn 1 ảnh ở danh sách bên trái\nđể xem trước")
        self.after_label.configure(image=None, text="—")
        self._update_count()

    def _update_count(self):
        self.count_label.configure(text=f"{len(self.file_rows)} ảnh")

    def _select_row(self, row):
        self.selected_row = row
        try:
            img = Image.open(row.filepath)
            self._show_image(self.before_label, img, max_size=(380, 380))
            self._update_after_preview()
        except Exception as e:
            messagebox.showerror("Lỗi", f"Không mở được ảnh:\n{e}")

    def _update_after_preview(self):
        if not self.selected_row:
            return
        try:
            settings = self._current_settings()
            result = process_image(self.selected_row.filepath, settings)
            self._show_image(self.after_label, result, max_size=(380, 380), on_container=self.after_container)
        except Exception as e:
            self.after_label.configure(image=None, text=f"Lỗi xem trước:\n{e}")

    def _show_image(self, label, img, max_size, on_container=None):
        preview = img.copy()
        preview.thumbnail(max_size)
        ctk_img = ctk.CTkImage(light_image=preview, dark_image=preview, size=preview.size)
        if on_container is not None:
            label.place_forget()
            label.configure(image=ctk_img, text="")
            label.image = ctk_img
            label.place(relx=0.5, rely=0.5, anchor="center")
        else:
            label.configure(image=ctk_img, text="")
            label.image = ctk_img

    def _current_settings(self) -> ProcessSettings:
        mode = "white_bg" if "Nền trắng" in self.mode_var.get() else "ai"
        return ProcessSettings(
            mode=mode, threshold=int(self.threshold_slider.get()), feather=bool(self.feather_var.get())
        )

    def _on_mode_change(self, value):
        is_white = "Nền trắng" in value
        state = "normal" if is_white else "disabled"
        self.threshold_slider.configure(state=state)
        self.feather_check.configure(state=state)
        if not is_white:
            try:
                import rembg  # noqa: F401
            except ImportError:
                self.status_label.configure(
                    text="⚠ Chưa cài rembg. Chạy: pip install rembg onnxruntime", text_color="orange"
                )
        else:
            self.status_label.configure(text="", text_color="gray")
        self._on_setting_change()

    def _on_threshold_change(self, value):
        self.threshold_label.configure(text=f"Ngưỡng trắng: {int(value)}")
        self._on_setting_change()

    def _on_setting_change(self):
        if self.selected_row:
            self._update_after_preview()

    def _choose_output_dir(self):
        folder = filedialog.askdirectory(title="Chọn thư mục lưu kết quả")
        if folder:
            self.output_dir_entry.delete(0, "end")
            self.output_dir_entry.insert(0, folder)

    def process_all(self):
        if not self.file_rows:
            messagebox.showinfo("Thông báo", "Chưa có ảnh nào trong danh sách.")
            return
        settings = self._current_settings()
        if settings.mode == "ai":
            try:
                import rembg  # noqa: F401
            except ImportError:
                messagebox.showerror(
                    "Thiếu thư viện", "Chế độ AI cần cài thêm:\n\npip install rembg onnxruntime"
                )
                return

        output_dir = self.output_dir_entry.get().strip()
        self.process_btn.configure(state="disabled", text="Đang xử lý...")
        self.progress_bar.set(0)
        self._save_bg_config(output_dir)

        threading.Thread(target=self._process_worker, args=(settings, output_dir), daemon=True).start()

    def _process_worker(self, settings, output_dir):
        total = len(self.file_rows)
        success, failed = 0, 0
        for i, row in enumerate(self.file_rows):
            self.after(0, lambda r=row: r.set_status("Đang xử lý...", "orange"))
            try:
                src = row.filepath
                out_dir = output_dir or os.path.join(os.path.dirname(src), "output_transparent")
                base = os.path.splitext(os.path.basename(src))[0]
                out_path = os.path.join(out_dir, f"{base}_transparent.png")
                process_and_save(src, out_path, settings)
                success += 1
                self.after(0, lambda r=row: r.set_status("✓ Xong", "#2fa572"))
            except Exception:
                failed += 1
                self.after(0, lambda r=row: r.set_status("✗ Lỗi", "red"))
                traceback.print_exc()
            progress = (i + 1) / total
            self.after(0, lambda p=progress: self.progress_bar.set(p))

        def finish():
            self.process_btn.configure(state="normal", text="▶ Xử lý tất cả")
            self.status_label.configure(
                text=f"Hoàn tất: {success} thành công, {failed} lỗi.",
                text_color="#2fa572" if failed == 0 else "orange",
            )

        self.after(0, finish)

    def _save_bg_config(self, output_dir: str):
        self.cfg.update(
            {
                "output_dir": output_dir,
                "threshold": int(self.threshold_slider.get()),
                "feather": bool(self.feather_var.get()),
                "mode": self._current_settings().mode,
            }
        )
        save_config(self.cfg)

    # =====================================================================
    # TAB 2: DONG DAU VAO PDF
    # =====================================================================
    def _build_tab_pdf(self, tab):
        tab.grid_columnconfigure(0, weight=0, minsize=300)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        panel = ctk.CTkScrollableFrame(tab, width=300)
        panel.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        ctk.CTkLabel(panel, text="1. Chọn file PDF", font=ctk.CTkFont(size=14, weight="bold")).pack(
            anchor="w", pady=(6, 4)
        )
        ctk.CTkButton(panel, text="📄 Chọn PDF...", command=self.pdf_choose_file).pack(fill="x")
        self.pdf_file_label = ctk.CTkLabel(panel, text="Chưa chọn file", text_color="gray", wraplength=270)
        self.pdf_file_label.pack(anchor="w", pady=(4, 10))

        nav_frame = ctk.CTkFrame(panel, fg_color="transparent")
        nav_frame.pack(fill="x", pady=(0, 14))
        nav_frame.grid_columnconfigure((0, 1, 2), weight=1)
        ctk.CTkButton(nav_frame, text="◀", width=40, command=self.pdf_prev_page).grid(row=0, column=0, sticky="w")
        self.pdf_page_label = ctk.CTkLabel(nav_frame, text="Trang -/-")
        self.pdf_page_label.grid(row=0, column=1)
        ctk.CTkButton(nav_frame, text="▶", width=40, command=self.pdf_next_page).grid(row=0, column=2, sticky="e")

        ctk.CTkLabel(panel, text="2. Chọn ảnh dấu / chữ ký", font=ctk.CTkFont(size=14, weight="bold")).pack(
            anchor="w", pady=(6, 4)
        )
        ctk.CTkButton(panel, text="🖼 Chọn ảnh dấu...", command=self.pdf_choose_stamp).pack(fill="x")
        self.stamp_file_label = ctk.CTkLabel(panel, text="Chưa chọn ảnh", text_color="gray", wraplength=270)
        self.stamp_file_label.pack(anchor="w", pady=(4, 8))

        self.stamp_transparent_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            panel, text="Ảnh này đã có nền trong suốt sẵn",
            variable=self.stamp_transparent_var, command=self._pdf_refresh_stamp_ready,
        ).pack(anchor="w", pady=(0, 6))

        self.pdf_threshold_label = ctk.CTkLabel(panel, text=f"Ngưỡng trắng (tự xóa nền): {self.cfg['threshold']}")
        self.pdf_threshold_label.pack(anchor="w")
        self.pdf_threshold_slider = ctk.CTkSlider(
            panel, from_=100, to=250, number_of_steps=150, command=self._pdf_on_threshold_change
        )
        self.pdf_threshold_slider.set(self.cfg["threshold"])
        self.pdf_threshold_slider.pack(fill="x", pady=(2, 12))

        ctk.CTkLabel(panel, text="3. Đặt vị trí dấu", font=ctk.CTkFont(size=14, weight="bold")).pack(
            anchor="w", pady=(6, 4)
        )
        ctk.CTkLabel(
            panel, text="👉 Click vào vị trí trên trang PDF (bên phải)\nđể đặt tâm con dấu.",
            text_color="gray", justify="left",
        ).pack(anchor="w", pady=(0, 8))

        ctk.CTkLabel(panel, text="Bề rộng dấu (pt):").pack(anchor="w")
        self.stamp_width_label = ctk.CTkLabel(
            panel, text=f"{self.stamp_width_pt:.0f} pt (~{self.stamp_width_pt/2.83:.0f} mm)"
        )
        self.stamp_width_label.pack(anchor="w")
        self.stamp_width_slider = ctk.CTkSlider(
            panel, from_=30, to=300, number_of_steps=270, command=self._pdf_on_width_change
        )
        self.stamp_width_slider.set(self.stamp_width_pt)
        self.stamp_width_slider.pack(fill="x", pady=(2, 8))

        ctk.CTkButton(
            panel, text="✕ Xóa vị trí đã đặt", fg_color="gray30", hover_color="gray20",
            command=self.pdf_clear_placement,
        ).pack(fill="x", pady=(0, 14))

        ctk.CTkLabel(panel, text="4. Lưu kết quả", font=ctk.CTkFont(size=14, weight="bold")).pack(
            anchor="w", pady=(6, 4)
        )
        self.pdf_output_entry = ctk.CTkEntry(panel, placeholder_text="(mặc định: <ten_file>_da_dong_dau.pdf)")
        self.pdf_output_entry.pack(fill="x", pady=(0, 6))
        ctk.CTkButton(panel, text="Chọn nơi lưu...", command=self._pdf_choose_output).pack(fill="x")

        self.pdf_save_btn = ctk.CTkButton(
            panel, text="💾 Lưu PDF đã đóng dấu", height=40, font=ctk.CTkFont(size=14, weight="bold"),
            command=self.pdf_save, fg_color="#2fa572", hover_color="#227a54",
        )
        self.pdf_save_btn.pack(fill="x", pady=(14, 6))

        self.pdf_status_label = ctk.CTkLabel(panel, text="", text_color="gray", wraplength=270, justify="left")
        self.pdf_status_label.pack(anchor="w", pady=(0, 10))

        right = ctk.CTkFrame(tab)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(0, weight=1)
        right.grid_columnconfigure(0, weight=1)

        self.pdf_canvas = tk.Canvas(right, bg="#2b2b2b", highlightthickness=0)
        self.pdf_canvas.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        self.pdf_canvas.bind("<Button-1>", self._pdf_on_canvas_click)

        self.pdf_canvas.create_text(
            300, 200, text="Chọn 1 file PDF để xem trước trang", fill="gray", font=("Segoe UI", 13)
        )

    def pdf_choose_file(self):
        path = filedialog.askopenfilename(title="Chọn PDF", filetypes=[("PDF", "*.pdf")])
        if not path:
            return
        try:
            self.pdf_doc = pdf_stamper.open_pdf(path)
        except Exception as e:
            messagebox.showerror("Lỗi", f"Không mở được PDF:\n{e}")
            return

        self.pdf_path = path
        self.page_count = len(self.pdf_doc)
        self.current_page_index = 0
        self.stamp_center_pdf = None
        self.pdf_file_label.configure(text=os.path.basename(path))
        self._pdf_load_current_page()

    def pdf_prev_page(self):
        if self.pdf_doc and self.current_page_index > 0:
            self.current_page_index -= 1
            self.stamp_center_pdf = None
            self._pdf_load_current_page()

    def pdf_next_page(self):
        if self.pdf_doc and self.current_page_index < self.page_count - 1:
            self.current_page_index += 1
            self.stamp_center_pdf = None
            self._pdf_load_current_page()

    def _pdf_load_current_page(self):
        if not self.pdf_doc:
            return
        self.pdf_page_label.configure(text=f"Trang {self.current_page_index + 1}/{self.page_count}")
        self.page_size_pt = pdf_stamper.get_page_size_pt(self.pdf_doc, self.current_page_index)
        self.canvas_base_img = pdf_stamper.render_page_preview(
            self.pdf_doc, self.current_page_index, max_dim_px=800
        )
        self._pdf_redraw_canvas()

    def pdf_choose_stamp(self):
        paths = filedialog.askopenfilenames(
            title="Chọn ảnh dấu",
            filetypes=[("Ảnh", " ".join(f"*{ext}" for ext in SUPPORTED_EXTS)), ("Tất cả", "*.*")],
        )
        if not paths:
            return
        self.stamp_path = paths[0]
        self.stamp_file_label.configure(text=os.path.basename(self.stamp_path))
        self._pdf_refresh_stamp_ready()

    def _pdf_refresh_stamp_ready(self):
        if not self.stamp_path:
            return
        try:
            settings = ProcessSettings(
                mode="white_bg", threshold=int(self.pdf_threshold_slider.get()), feather=True
            )
            self.stamp_pil_ready = pdf_stamper.prepare_stamp_image(
                self.stamp_path, self.stamp_transparent_var.get(), settings
            )
            state = "disabled" if self.stamp_transparent_var.get() else "normal"
            self.pdf_threshold_slider.configure(state=state)
            self._pdf_redraw_canvas()
        except Exception as e:
            messagebox.showerror("Lỗi", f"Không xử lý được ảnh dấu:\n{e}")

    def _pdf_on_threshold_change(self, value):
        self.pdf_threshold_label.configure(text=f"Ngưỡng trắng (tự xóa nền): {int(value)}")
        self._pdf_refresh_stamp_ready()

    def _pdf_on_width_change(self, value):
        self.stamp_width_pt = float(value)
        self.stamp_width_label.configure(
            text=f"{self.stamp_width_pt:.0f} pt (~{self.stamp_width_pt/2.83:.0f} mm)"
        )
        self._pdf_redraw_canvas()

    def pdf_clear_placement(self):
        self.stamp_center_pdf = None
        self._pdf_redraw_canvas()

    def _pdf_on_canvas_click(self, event):
        if self.canvas_base_img is None:
            return
        pt_per_px = self.canvas_scale_pt_per_px
        pdf_x = event.x * pt_per_px
        pdf_y = event.y * pt_per_px
        page_w, page_h = self.page_size_pt
        pdf_x = max(0, min(page_w, pdf_x))
        pdf_y = max(0, min(page_h, pdf_y))
        self.stamp_center_pdf = (pdf_x, pdf_y)
        self._pdf_redraw_canvas()

    def _pdf_redraw_canvas(self):
        self.pdf_canvas.delete("all")
        if self.canvas_base_img is None:
            self.pdf_canvas.create_text(
                300, 200, text="Chọn 1 file PDF để xem trước trang", fill="gray", font=("Segoe UI", 13)
            )
            return

        page_w_pt, page_h_pt = self.page_size_pt
        img_w_px, img_h_px = self.canvas_base_img.size
        self.canvas_scale_pt_per_px = page_w_pt / img_w_px

        composite = self.canvas_base_img.convert("RGBA")

        if self.stamp_center_pdf is not None and self.stamp_pil_ready is not None:
            cx_pt, cy_pt = self.stamp_center_pdf
            w_img, h_img = self.stamp_pil_ready.size
            aspect = h_img / w_img
            width_px = self.stamp_width_pt / self.canvas_scale_pt_per_px
            height_px = width_px * aspect

            stamp_resized = self.stamp_pil_ready.resize(
                (max(1, int(width_px)), max(1, int(height_px)))
            )
            cx_px = cx_pt / self.canvas_scale_pt_per_px
            cy_px = cy_pt / self.canvas_scale_pt_per_px
            paste_x = int(cx_px - width_px / 2)
            paste_y = int(cy_px - height_px / 2)
            composite.alpha_composite(stamp_resized, (paste_x, paste_y))

        self.canvas_photo = ImageTk.PhotoImage(composite.convert("RGB"))
        self.pdf_canvas.config(width=img_w_px, height=img_h_px)
        self.pdf_canvas.create_image(0, 0, anchor="nw", image=self.canvas_photo)

    def _pdf_choose_output(self):
        path = filedialog.asksaveasfilename(
            title="Lưu PDF", defaultextension=".pdf", filetypes=[("PDF", "*.pdf")]
        )
        if path:
            self.pdf_output_entry.delete(0, "end")
            self.pdf_output_entry.insert(0, path)

    def pdf_save(self):
        if not self.pdf_doc or not self.pdf_path:
            messagebox.showinfo("Thông báo", "Chưa chọn file PDF.")
            return
        if not self.stamp_pil_ready:
            messagebox.showinfo("Thông báo", "Chưa chọn ảnh dấu.")
            return
        if self.stamp_center_pdf is None:
            messagebox.showinfo("Thông báo", "Chưa đặt vị trí dấu.\nClick vào trang PDF để chọn vị trí.")
            return

        out_path = self.pdf_output_entry.get().strip()
        if not out_path:
            base, ext = os.path.splitext(self.pdf_path)
            out_path = f"{base}_da_dong_dau.pdf"

        try:
            cx, cy = self.stamp_center_pdf
            placement = pdf_stamper.StampPlacement(
                page_index=self.current_page_index, center_x_pt=cx, center_y_pt=cy, width_pt=self.stamp_width_pt
            )
            pdf_stamper.stamp_page(self.pdf_doc, placement, self.stamp_pil_ready)
            pdf_stamper.save_pdf(self.pdf_doc, out_path)

            self.cfg["stamp_width_pt"] = self.stamp_width_pt
            save_config(self.cfg)

            self.pdf_status_label.configure(text=f"✓ Đã lưu: {out_path}", text_color="#2fa572")
            messagebox.showinfo("Thành công", f"Đã lưu PDF:\n{out_path}")

            self.pdf_doc = pdf_stamper.open_pdf(out_path)
            self.pdf_path = out_path
            self.stamp_center_pdf = None
            self._pdf_load_current_page()
        except Exception as e:
            traceback.print_exc()
            messagebox.showerror("Lỗi", f"Không lưu được PDF:\n{e}")


if __name__ == "__main__":
    app = App()
    app.mainloop()
