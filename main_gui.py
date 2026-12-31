import re
import threading
from tkinter import ttk, messagebox
import customtkinter as ctk

from config import CURRENT_LEAGUE, METAMOD_WEAPON_COST_TEXT
from market_api import fetch_poe_ninja_prices
from currency_flip import calculate_manual_flip, scan_currency_arbitrage, watch_currency_loop
from item_parser import parse_item_and_report
from patch_radar import check_patch_notes_gui
from ocr_overlay import PoEOCROverlay

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class PoECraftSuiteApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(f"PoE Craft Suite — {CURRENT_LEAGUE}")
        self.geometry("1120x690")
        self.minsize(960, 600)

        self.market_cache = []
        self.flip_stop_event = threading.Event()
        self.flip_watching = False

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Sidebar
        self.sidebar = ctk.CTkFrame(self, width=225, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(10, weight=1)

        ctk.CTkLabel(self.sidebar, text="⚒️ PoE Craft Suite", font=ctk.CTkFont(size=18, weight="bold")).grid(row=0, column=0, padx=16, pady=(20, 4))
        self.league_lbl = ctk.CTkLabel(self.sidebar, text=f"League: {CURRENT_LEAGUE}", text_color="#4fc3f7", font=ctk.CTkFont(size=12))
        self.league_lbl.grid(row=1, column=0, padx=16, pady=(0, 16))

        nav_items = [
            ("📈 Thị trường (poe.ninja)", "market"),
            ("💱 Flip Currency (Demand)", "flip"),
            ("💰 Tính ROI & Chi phí", "roi"),
            ("🔍 Tạo Regex Stash", "regex"),
            ("💎 Phân tích đồ (Ctrl+Alt+C)", "parser"),
            ("💠 Gợi ý Cluster Jewel", "cluster"),
            ("📡 Radar Patch -> Discord", "patch"),
        ]
        for idx, (label, key) in enumerate(nav_items, start=2):
            ctk.CTkButton(self.sidebar, text=label, anchor="w", height=38, command=lambda k=key: self.show_frame(k)).grid(row=idx, column=0, padx=12, pady=4, sticky="ew")

        ctk.CTkButton(
            self.sidebar, text="👁️ Mở Overlay OCR", fg_color="#2e7d32", hover_color="#1b5e20", height=40,
            command=lambda: PoEOCROverlay(self)
        ).grid(row=11, column=0, padx=12, pady=16, sticky="ew")

        # Khung nội dung chính
        self.container = ctk.CTkFrame(self, corner_radius=10)
        self.container.grid(row=0, column=1, padx=14, pady=14, sticky="nsew")
        self.container.grid_columnconfigure(0, weight=1)
        self.container.grid_rowconfigure(0, weight=1)

        self.frames = {}
        self.build_market_frame()
        self.build_flip_frame()
        self.build_roi_frame()
        self.build_regex_frame()
        self.build_parser_frame()
        self.build_cluster_frame()
        self.build_patch_frame()
        self.show_frame("market")

    def show_frame(self, key):
        for f in self.frames.values():
            f.grid_forget()
        self.frames[key].grid(row=0, column=0, sticky="nsew", padx=16, pady=16)

    # --- TAB 1: THỊ TRƯỜNG ---
    def build_market_frame(self):
        frame = ctk.CTkFrame(self.container, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(frame, text="📈 Quét giá & Thanh khoản (poe.ninja)", font=ctk.CTkFont(size=20, weight="bold")).grid(row=0, column=0, sticky="w", pady=(0, 10))
        bar = ctk.CTkFrame(frame)
        bar.grid(row=1, column=0, sticky="ew", pady=(0, 10))

        self.league_entry = ctk.CTkEntry(bar, width=120, placeholder_text="League")
        self.league_entry.insert(0, CURRENT_LEAGUE)
        self.league_entry.pack(side="left", padx=6, pady=8)

        self.type_combo = ctk.CTkComboBox(bar, values=["ClusterJewel", "BaseType", "Currency", "Essence", "Fossil"], width=140)
        self.type_combo.set("ClusterJewel")
        self.type_combo.pack(side="left", padx=6)

        ctk.CTkButton(bar, text="Tải dữ liệu", width=110, command=self.load_market_data).pack(side="left", padx=6)
        self.filter_entry = ctk.CTkEntry(bar, placeholder_text="Lọc nhanh (vd: Fire, Bow, Hubris...)")
        self.filter_entry.pack(side="left", fill="x", expand=True, padx=6)
        self.filter_entry.bind("<KeyRelease>", lambda e: self.render_market_table())

        style = ttk.Style()
        style.theme_use("default")
        style.configure("Treeview", background="#1e1e1e", foreground="#f0f0f0", fieldbackground="#1e1e1e", rowheight=26, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", background="#2b2b2b", foreground="#4fc3f7", font=("Segoe UI", 10, "bold"))

        self.tree = ttk.Treeview(frame, columns=("name", "count", "chaos"), show="headings")
        self.tree.heading("name", text="Tên vật phẩm / Phôi")
        self.tree.heading("count", text="Số lượng (SL)")
        self.tree.heading("chaos", text="Giá (Chaos)")
        self.tree.column("name", width=470)
        self.tree.column("count", width=110, anchor="center")
        self.tree.column("chaos", width=120, anchor="e")
        self.tree.grid(row=2, column=0, sticky="nsew")

        self.market_status = ctk.CTkLabel(frame, text="Nhấn 'Tải dữ liệu' để lấy bảng giá mới nhất.", text_color="#aaaaaa")
        self.market_status.grid(row=3, column=0, sticky="w", pady=(6, 0))
        self.frames["market"] = frame

    def load_market_data(self):
        lg = self.league_entry.get().strip() or CURRENT_LEAGUE
        itype = self.type_combo.get()
        self.league_lbl.configure(text=f"League: {lg}")
        self.market_status.configure(text=f"Đang tải {itype} từ poe.ninja ({lg})...")

        def worker():
            items = fetch_poe_ninja_prices(lg, itype)
            self.market_cache = items
            self.after(0, lambda: (
                self.render_market_table(),
                self.market_status.configure(text=f"Đã tải {len(items)} mục (sắp xếp theo SL thanh khoản)." if items else "Không lấy được dữ liệu (kiểm tra lại tên League).")
            ))
        threading.Thread(target=worker, daemon=True).start()

    def render_market_table(self):
        self.tree.delete(*self.tree.get_children())
        kw = self.filter_entry.get().strip().lower()
        shown = [x for x in self.market_cache if kw in x["name"].lower()] if kw else self.market_cache
        for it in shown[:100]:
            self.tree.insert("", "end", values=(it["name"], it["count"], f"{it['chaos']:.2f}"))

    # --- TAB 2: FLIP CURRENCY ---
    def build_flip_frame(self):
        frame = ctk.CTkFrame(self.container, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(3, weight=1)

        ctk.CTkLabel(frame, text="💱 Flip Currency (Ưu tiên Demand → Lệch → Gold)", font=ctk.CTkFont(size=20, weight="bold")).grid(row=0, column=0, sticky="w", pady=(0, 8))

        calc_box = ctk.CTkFrame(frame)
        calc_box.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self.flip_buy = ctk.CTkEntry(calc_box, width=115, placeholder_text="Mua (Chaos/unit)")
        self.flip_buy.pack(side="left", padx=5, pady=8)
        self.flip_sell = ctk.CTkEntry(calc_box, width=115, placeholder_text="Bán (Chaos/unit)")
        self.flip_sell.pack(side="left", padx=5)
        self.flip_qty = ctk.CTkEntry(calc_box, width=90, placeholder_text="Số lượng")
        self.flip_qty.insert(0, "100")
        self.flip_qty.pack(side="left", padx=5)
        self.flip_div = ctk.CTkEntry(calc_box, width=105, placeholder_text="1 Div = ? c")
        self.flip_div.insert(0, "150")
        self.flip_div.pack(side="left", padx=5)
        self.flip_gold = ctk.CTkEntry(calc_box, width=105, placeholder_text="Phí Gold (tuỳ)")
        self.flip_gold.pack(side="left", padx=5)
        ctk.CTkButton(calc_box, text="Tính Flip", width=95, command=self.run_manual_flip).pack(side="left", padx=6)

        self.flip_res_lbl = ctk.CTkLabel(frame, text="Nhập giá Mua / Bán thực tế trên Faustus rồi bấm 'Tính Flip'.", text_color="#4fc3f7")
        self.flip_res_lbl.grid(row=2, column=0, sticky="w", pady=(0, 8))

        cols = ("name", "sl", "buy", "sell", "spread", "gold", "c_per_gold")
        self.flip_tree = ttk.Treeview(frame, columns=cols, show="headings")
        self.flip_tree.heading("name", text="Currency")
        self.flip_tree.heading("sl", text="Demand (SL)")
        self.flip_tree.heading("buy", text="Mua (-5%)")
        self.flip_tree.heading("sell", text="Bán (+5%)")
        self.flip_tree.heading("spread", text="Lệch/unit")
        self.flip_tree.heading("gold", text="Gold (est)")
        self.flip_tree.heading("c_per_gold", text="Chaos/Gold")
        self.flip_tree.column("name", width=210)
        self.flip_tree.column("sl", width=95, anchor="center")
        self.flip_tree.column("buy", width=85, anchor="e")
        self.flip_tree.column("sell", width=85, anchor="e")
        self.flip_tree.column("spread", width=90, anchor="e")
        self.flip_tree.column("gold", width=80, anchor="center")
        self.flip_tree.column("c_per_gold", width=95, anchor="e")
        self.flip_tree.grid(row=3, column=0, sticky="nsew")

        bar = ctk.CTkFrame(frame)
        bar.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        ctk.CTkButton(bar, text="Quét tỷ giá poe.ninja", command=self.load_flip_table).pack(side="left", padx=6, pady=6)
        self.flip_watch_btn = ctk.CTkButton(
            bar, text="📡 Bật báo Discord (5 phút)", fg_color="#2e7d32", hover_color="#1b5e20",
            command=self.toggle_flip_watch,
        )
        self.flip_watch_btn.pack(side="left", padx=6, pady=6)
        self.flip_status = ctk.CTkLabel(bar, text="Kết quả sắp xếp theo Demand (SL) cao nhất trước.", text_color="#aaaaaa")
        self.flip_status.pack(side="left", padx=8)
        self.frames["flip"] = frame

    def run_manual_flip(self):
        try:
            buy_c = float(self.flip_buy.get() or 0)
            sell_c = float(self.flip_sell.get() or 0)
            qty = float(self.flip_qty.get() or 0)
            div_rate = float(self.flip_div.get() or 150)
            gold = float(self.flip_gold.get() or 0)
        except ValueError:
            messagebox.showerror("Lỗi", "Vui lòng chỉ nhập số!")
            return
        r = calculate_manual_flip(buy_c, sell_c, div_rate, qty, gold)
        gold_txt = f" | Hiệu suất Gold: {r['c_per_gold']:.2f} c/Gold" if gold > 0 else ""
        color = "#00e676" if r["profit_c"] > 0 else "#ff5252"
        self.flip_res_lbl.configure(
            text=f"Vốn: {r['cost_c']:.0f} c | Thu về: {r['rev_c']:.0f} c | LÃI RÒNG: {r['profit_c']:+.1f} c ({r['profit_div']:+.2f} Div) | ROI: {r['roi']:+.1f}%{gold_txt}",
            text_color=color,
        )

    def load_flip_table(self):
        lg = self.league_entry.get().strip() or CURRENT_LEAGUE
        self.flip_status.configure(text=f"Đang quét tỷ giá Currency ({lg})...")

        def worker():
            div_rate, rows = scan_currency_arbitrage(lg)
            def update_ui():
                if div_rate > 0:
                    self.flip_div.delete(0, "end")
                    self.flip_div.insert(0, f"{div_rate:.1f}")
                self.flip_tree.delete(*self.flip_tree.get_children())
                for it in rows[:60]:
                    self.flip_tree.insert("", "end", values=(
                        it["name"], it["count"], f"{it['buy_target']:.2f} c",
                        f"{it['sell_target']:.2f} c", f"{it['spread_c']:.2f} c",
                        f"{it['est_gold']}", f"{it['c_per_gold']:.2f}",
                    ))
                self.flip_status.configure(text=f"Xong! 1 Divine ≈ {div_rate:.1f} Chaos ({len(rows)} loại Currency).")
            self.after(0, update_ui)
        threading.Thread(target=worker, daemon=True).start()

    def toggle_flip_watch(self):
        if not self.flip_watching:
            lg = self.league_entry.get().strip() or CURRENT_LEAGUE
            self.flip_stop_event.clear()
            self.flip_watching = True
            self.flip_watch_btn.configure(text="⏹ Dừng báo Discord", fg_color="#c62828", hover_color="#8e0000")
            self.flip_status.configure(text=f"Đang theo dõi {lg} mỗi 5 phút...")
            def log_cb(msg):
                self.after(0, lambda m=msg: self.flip_status.configure(text=m.strip()))
            threading.Thread(target=watch_currency_loop, args=(self.flip_stop_event, log_cb, lg, 300, 3.0), daemon=True).start()
        else:
            self.flip_stop_event.set()
            self.flip_watching = False
            self.flip_watch_btn.configure(text="📡 Bật báo Discord (5 phút)", fg_color="#2e7d32", hover_color="#1b5e20")
            self.flip_status.configure(text="Đang dừng theo dõi...")

    # --- TAB 3: TÍNH ROI ---
    def build_roi_frame(self):
        frame = ctk.CTkFrame(self.container, fg_color="transparent")
        ctk.CTkLabel(frame, text="💰 Máy tính Chi phí Craft & ROI", font=ctk.CTkFont(size=20, weight="bold")).pack(anchor="w", pady=(0, 8))
        ctk.CTkLabel(frame, text=f"Lưu ý Meta 3.30: Khóa Prefix/Suffix vũ khí = {METAMOD_WEAPON_COST_TEXT}", text_color="#ffb74d").pack(anchor="w", pady=(0, 14))

        self.roi_inputs = {}
        fields = [
            ("Giá mua phôi (Divine):", "base", "1"),
            ("Chi phí mỗi lần bấm (Divine):", "try_cost", "0.05"),
            ("Số lần bấm trung bình:", "tries", "30"),
            ("Chi phí phụ / Metamod / Bench (Divine):", "extra", "0"),
            ("Giá bán dự kiến trên Trade (Divine):", "sell", "6"),
        ]
        for lbl, key, default in fields:
            row = ctk.CTkFrame(frame, fg_color="transparent")
            row.pack(fill="x", pady=5)
            ctk.CTkLabel(row, text=lbl, width=280, anchor="w").pack(side="left")
            ent = ctk.CTkEntry(row, width=180)
            ent.insert(0, default)
            ent.pack(side="left")
            self.roi_inputs[key] = ent

        ctk.CTkButton(frame, text="Tính toán ngay", height=38, command=self.calc_roi).pack(anchor="w", pady=14)
        self.roi_result = ctk.CTkTextbox(frame, height=160, font=ctk.CTkFont(size=14))
        self.roi_result.pack(fill="x")
        self.frames["roi"] = frame

    def calc_roi(self):
        try:
            b = float(self.roi_inputs["base"].get() or 0)
            c = float(self.roi_inputs["try_cost"].get() or 0)
            t = float(self.roi_inputs["tries"].get() or 1)
            e = float(self.roi_inputs["extra"].get() or 0)
            s = float(self.roi_inputs["sell"].get() or 0)
        except ValueError:
            messagebox.showerror("Lỗi", "Vui lòng chỉ nhập số!")
            return
        total = b + c * t + e
        profit = s - total
        roi = (profit / total * 100) if total > 0 else 0
        verdict = "✅ KÈO THƠM (ROI >= 40%)" if roi >= 40 else ("🟡 CÓ LỜI NHẸ" if roi > 0 else "🔴 LỖ - NÊN BỎ QUA")
        self.roi_result.delete("1.0", "end")
        self.roi_result.insert("1.0", f"• Tổng vốn dự kiến : {total:.2f} Divine\n• Giá bán dự kiến  : {s:.2f} Divine\n• Lãi / Lỗ ròng    : {profit:+.2f} Divine\n• ROI              : {roi:+.1f}%\n\n-> Đánh giá: {verdict}")

    # --- TAB 4: REGEX ---
    def build_regex_frame(self):
        frame = ctk.CTkFrame(self.container, fg_color="transparent")
        ctk.CTkLabel(frame, text="🔍 Tạo Regex lọc Stash Tab", font=ctk.CTkFont(size=20, weight="bold")).pack(anchor="w", pady=(0, 8))
        ctk.CTkLabel(frame, text="Nhập các từ khóa mod cách nhau bằng dấu phẩy (,):").pack(anchor="w")
        self.regex_in = ctk.CTkEntry(frame, placeholder_text="vd: 40% more, ruthless, faster attacks, burning damage", height=36)
        self.regex_in.pack(fill="x", pady=10)

        btns = ctk.CTkFrame(frame, fg_color="transparent")
        btns.pack(fill="x", pady=4)
        ctk.CTkButton(btns, text="Tạo Regex", command=self.gen_regex).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Copy vào Clipboard", fg_color="#2e7d32", command=self.copy_regex).pack(side="left")

        self.regex_out = ctk.CTkTextbox(frame, height=120, font=ctk.CTkFont(family="Consolas", size=13))
        self.regex_out.pack(fill="x", pady=12)
        self.regex_len = ctk.CTkLabel(frame, text="Độ dài: 0 / 250 ký tự")
        self.regex_len.pack(anchor="w")
        self.frames["regex"] = frame

    def gen_regex(self):
        raw = self.regex_in.get().strip()
        if not raw:
            return
        kws = [k.strip().lower() for k in raw.split(",") if k.strip()]
        res = '"' + "|".join(re.escape(k).replace(r"\ ", " ") for k in kws) + '"'
        self.regex_out.delete("1.0", "end")
        self.regex_out.insert("1.0", res)
        self.regex_len.configure(text=f"Độ dài: {len(res)} / 250 ký tự" + (" ⚠️ VƯỢT GIỚI HẠN!" if len(res) > 250 else ""))

    def copy_regex(self):
        txt = self.regex_out.get("1.0", "end").strip()
        if txt:
            self.clipboard_clear()
            self.clipboard_append(txt)

    # --- TAB 5: PHÂN TÍCH ĐỒ ---
    def build_parser_frame(self):
        frame = ctk.CTkFrame(self.container, fg_color="transparent")
        frame.grid_columnconfigure((0, 1), weight=1)
        frame.grid_rowconfigure(2, weight=1)
        ctk.CTkLabel(frame, text="💎 Phân tích đồ (Ctrl+Alt+C + RePoE)", font=ctk.CTkFont(size=20, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        opt = ctk.CTkFrame(frame, fg_color="transparent")
        opt.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self.p_cost = ctk.CTkEntry(opt, width=130, placeholder_text="Vốn (Div)")
        self.p_cost.pack(side="left", padx=(0, 6))
        self.p_sell = ctk.CTkEntry(opt, width=130, placeholder_text="Giá bán (Div)")
        self.p_sell.pack(side="left", padx=6)
        ctk.CTkButton(opt, text="Phân tích ngay", command=self.run_parser).pack(side="left", padx=8)

        self.parser_in = ctk.CTkTextbox(frame, font=ctk.CTkFont(family="Consolas", size=12))
        self.parser_in.grid(row=2, column=0, sticky="nsew", padx=(0, 6))
        self.parser_in.insert("1.0", "Dán nội dung copy bằng [Ctrl + Alt + C] từ game PoE vào đây...")

        self.parser_out = ctk.CTkTextbox(frame, font=ctk.CTkFont(family="Consolas", size=12))
        self.parser_out.grid(row=2, column=1, sticky="nsew", padx=(6, 0))
        self.frames["parser"] = frame

    def run_parser(self):
        raw = self.parser_in.get("1.0", "end").strip()
        try:
            c = float(self.p_cost.get() or 0)
            s = float(self.p_sell.get() or 0)
        except ValueError:
            c, s = 0, 0
        self.parser_out.delete("1.0", "end")
        self.parser_out.insert("1.0", parse_item_and_report(raw, c, s))

    # --- TAB 6: GỢI Ý CLUSTER JEWEL ---
    def build_cluster_frame(self):
        frame = ctk.CTkFrame(self.container, fg_color="transparent")
        ctk.CTkLabel(frame, text="💠 Gợi ý Cluster Jewel an toàn dễ bán", font=ctk.CTkFont(size=20, weight="bold")).pack(anchor="w", pady=(0, 10))
        box = ctk.CTkTextbox(frame, font=ctk.CTkFont(size=14))
        box.pack(fill="both", expand=True)
        box.insert("1.0",
            "1. Large Fire Damage (8 Passives, ilvl 68+ / 75+):\n"
            "   • Mục tiêu: Burning Bright + Widespread Destruction + Prismatic Heart / Cremator\n"
            "   • Cách làm: Harvest Reforge Fire hoặc Fossil (Scorched + Prismatic).\n\n"
            "2. Medium Burning / Fire DoT Multiplier (4-5 Passives, ilvl 68+):\n"
            "   • Mục tiêu: Flow of Life + Blowback / Cooked Alive (rất hot cho RF)\n"
            "   • Cách làm: Alt + Aug + Regal hoặc Harvest Reforge Fire.\n\n"
            "3. Medium Poison / Low Tolerance (4-5 Passives):\n"
            "   • Mục tiêu: Low Tolerance + 1 Notable ngon\n"
            "   • Cách làm: Alt + Aug + Regal hoặc Harvest Reforge Chaos."
        )
        box.configure(state="disabled")
        self.frames["cluster"] = frame

    # --- TAB 7: PATCH RADAR ---
    def build_patch_frame(self):
        frame = ctk.CTkFrame(self.container, fg_color="transparent")
        ctk.CTkLabel(frame, text="📡 Radar Patch Notes -> Discord", font=ctk.CTkFont(size=20, weight="bold")).pack(anchor="w", pady=(0, 10))
        ctk.CTkButton(frame, text="Quét kiểm tra Patch Notes ngay", command=self.run_patch_check).pack(anchor="w", pady=(0, 10))
        self.patch_log = ctk.CTkTextbox(frame, font=ctk.CTkFont(family="Consolas", size=12))
        self.patch_log.pack(fill="both", expand=True)
        self.frames["patch"] = frame

    def run_patch_check(self):
        self.patch_log.insert("end", "Đang quét RSS chính thức của Path of Exile...\n")
        threading.Thread(
            target=check_patch_notes_gui,
            args=(lambda msg: self.after(0, lambda m=msg: self.patch_log.insert("end", m)),),
            daemon=True,
        ).start()


if __name__ == "__main__":
    app = PoECraftSuiteApp()
    app.mainloop()