import time
import threading
import winsound
import tkinter as tk
import mss
from PIL import Image, ImageOps
import pytesseract
from config import TESSERACT_CMD

pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD


class PoEOCROverlay(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("PoE OCR Safe Overlay")
        self.geometry("420x250+120+120")
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.88)
        self.configure(bg="#111111")

        self.scanning = False
        self.target_keywords = ["40% more", "ruthless", "faster attacks", "burning damage"]
        self.alert_banner = None

        ctrl = tk.Frame(self, bg="#1e1e1e")
        ctrl.pack(fill=tk.X, padx=2, pady=2)
        tk.Label(ctrl, text="Từ khóa:", bg="#1e1e1e", fg="#ccc", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=4)
        self.kw_entry = tk.Entry(ctrl, width=38, font=("Segoe UI", 8))
        self.kw_entry.insert(0, ", ".join(self.target_keywords))
        self.kw_entry.pack(side=tk.LEFT, padx=4)

        btns = tk.Frame(self, bg="#1e1e1e")
        btns.pack(fill=tk.X, padx=2, pady=2)
        self.toggle_btn = tk.Button(btns, text="▶ Bắt đầu quét", command=self.toggle_scan, bg="#2e7d32", fg="white", font=("Segoe UI", 9, "bold"))
        self.toggle_btn.pack(side=tk.LEFT, padx=4, pady=2)
        self.status_lbl = tk.Label(btns, text="Đang chờ...", bg="#1e1e1e", fg="#aaa", font=("Segoe UI", 8))
        self.status_lbl.pack(side=tk.LEFT, padx=6)

        self.scan_frame = tk.Frame(self, bg="#000000", highlightthickness=3, highlightbackground="#00b0ff")
        self.scan_frame.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.wm_attributes("-transparentcolor", "#000000")
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def toggle_scan(self):
        if not self.scanning:
            self.target_keywords = [k.strip().lower() for k in self.kw_entry.get().split(",") if k.strip()]
            if not self.target_keywords:
                return
            if self.alert_banner:
                self.alert_banner.place_forget()
            self.scan_frame.config(highlightthickness=3, highlightbackground="#00b0ff")
            self.scanning = True
            self.toggle_btn.config(text="⏹ Dừng quét", bg="#c62828")
            self.status_lbl.config(text="Đang quét...", fg="#4fc3f7")
            threading.Thread(target=self.scan_loop, daemon=True).start()
        else:
            self.scanning = False
            self.toggle_btn.config(text="▶ Bắt đầu quét", bg="#2e7d32")
            self.status_lbl.config(text="Đã dừng", fg="#aaa")

    def scan_loop(self):
        with mss.mss() as sct:
            while self.scanning:
                try:
                    x, y = self.scan_frame.winfo_rootx(), self.scan_frame.winfo_rooty()
                    w, h = self.scan_frame.winfo_width(), self.scan_frame.winfo_height()
                    if w > 20 and h > 20:
                        sct_img = sct.grab({"top": y, "left": x, "width": w, "height": h})
                        img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
                        gray = ImageOps.grayscale(img).resize((int(img.width * 1.5), int(img.height * 1.5)), Image.Resampling.LANCZOS)
                        text = pytesseract.image_to_string(gray.point(lambda p: 255 if p > 140 else 0, "1"), config="--psm 6").lower()
                        matched = [kw for kw in self.target_keywords if kw in text]
                        if matched:
                            self.after(0, self.on_match, matched)
                            break
                except Exception:
                    pass
                time.sleep(0.35)

    def on_match(self, matched):
        self.scanning = False
        self.toggle_btn.config(text="▶ Tiếp tục quét", bg="#2e7d32")
        self.scan_frame.config(highlightbackground="#00e676", highlightthickness=8)
        msg = f"⛔ DỪNG LẠI!\nTRÚNG MOD:\n{', '.join(matched).upper()}"
        if not self.alert_banner:
            self.alert_banner = tk.Label(self.scan_frame, text=msg, bg="#00c853", fg="#000", font=("Segoe UI", 13, "bold"))
        else:
            self.alert_banner.config(text=msg)
        self.alert_banner.place(relx=0.5, rely=0.5, anchor=tk.CENTER, relwidth=0.95, relheight=0.85)
        threading.Thread(target=lambda: (winsound.Beep(1400, 220), winsound.Beep(1800, 320)), daemon=True).start()

    def on_close(self):
        self.scanning = False
        self.destroy()