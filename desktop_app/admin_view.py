import re
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from api_client import ApiError
from login_view import draw_berdemart_logo
from theme import COLORS, STATUS_LABEL, apply_row_tags, money

COMMON_PASSWORDS = {
    "12345678",
    "123456789",
    "1234567890",
    "password",
    "password1",
    "password123",
    "admin123",
    "admin1234",
    "qwerty123",
    "qwertyuiop",
    "abc12345",
    "letmein",
    "welcome1",
    "shelflife",
    "shelflife123",
    "admin",
    "root",
    "passw0rd",
    "p@ssw0rd",
    "iloveyou",
    "monkey123",
    "dragon123",
}

ASC_NUM_SEQ = "0123456789"
DESC_NUM_SEQ = "9876543210"


def _has_number_sequence(value: str, length: int = 4) -> bool:
    for run in re.findall(r"\d+", value or ""):
        if len(run) < length:
            continue
        for i in range(len(run) - length + 1):
            chunk = run[i : i + length]
            if chunk in ASC_NUM_SEQ or chunk in DESC_NUM_SEQ:
                return True
    return False


def _has_repeated_chars(value: str, run_length: int = 3) -> bool:
    if not value:
        return False
    if len(set(value)) == 1:
        return True
    return bool(re.search(rf"(.)\1{{{run_length - 1},}}", value))


def _evaluate_client_password(pwd: str, confirm_pwd: str, username: str = "", email: str = "") -> list[str]:
    issues: list[str] = []
    if not pwd:
        issues.append("Password is required.")
        return issues

    if len(pwd) < 8:
        issues.append("Password must be at least 8 characters long.")
    if pwd.isdigit():
        issues.append("Numbers only are not allowed.")
    if pwd.isalpha():
        issues.append("Letters only are not allowed.")
    if not re.search(r"[A-Z]", pwd):
        issues.append("Password must contain at least one uppercase letter.")
    if not re.search(r"[a-z]", pwd):
        issues.append("Password must contain at least one lowercase letter.")
    if not re.search(r"[0-9]", pwd):
        issues.append("Password must contain at least one number.")
    if not re.search(r"[^A-Za-z0-9]", pwd):
        issues.append("Password must contain at least one special character.")

    lowered = pwd.lower()
    if lowered in COMMON_PASSWORDS:
        issues.append("This password is too common. Please choose a stronger password.")
    if _has_repeated_chars(pwd, run_length=3):
        issues.append("Repeated characters are not allowed.")
    if _has_number_sequence(pwd, length=4):
        issues.append("Simple number sequences are not allowed.")
    if username and username.strip().lower() in lowered:
        issues.append("Password cannot contain the username.")
    if email and "@" in email:
        prefix = email.split("@", 1)[0].strip().lower()
        if len(prefix) >= 3 and prefix in lowered:
            issues.append("Password cannot contain your email prefix.")

    if confirm_pwd and pwd != confirm_pwd:
        issues.append("Passwords do not match.")

    return issues


def _extract_api_error_lines(exc: ApiError, role: str = "") -> list[str]:
    messages: list[str] = []
    candidates = []
    is_admin_role = str(role or "").strip().lower() == "admin"

    for attr in ("payload", "data", "detail", "errors"):
        val = getattr(exc, attr, None)
        if val is not None:
            candidates.append(val)

    resp = getattr(exc, "response", None)
    if resp is not None:
        try:
            candidates.append(resp.json())
        except Exception:
            pass

    def _normalize_msg(text: str, from_email_field: bool = False) -> str:
        clean = str(text).strip()
        if not clean:
            return ""
        low = clean.lower()
        if is_admin_role and (
            from_email_field
            or "email address is required" in low
            or "email is required" in low
            or "enter a valid email" in low
            or ("email" in low and ("required" in low or "valid" in low))
        ):
            return "Email Required for admin"
        return clean

    def _add(text: str, from_email_field: bool = False):
        norm = _normalize_msg(text, from_email_field=from_email_field)
        if norm and norm not in messages:
            messages.append(norm)

    def _collect(obj, from_email_field: bool = False):
        if isinstance(obj, str):
            _add(obj, from_email_field=from_email_field)
        elif isinstance(obj, list):
            for item in obj:
                _collect(item, from_email_field=from_email_field)
        elif isinstance(obj, dict):
            if isinstance(obj.get("error_list"), list):
                for item in obj["error_list"]:
                    _collect(item, from_email_field=from_email_field)
            if isinstance(obj.get("errors"), dict):
                for field_name, f_msgs in obj["errors"].items():
                    is_email_key = str(field_name).strip().lower() == "email"
                    _collect(f_msgs, from_email_field=is_email_key)
            for k, v in obj.items():
                if k in ("error_list", "errors"):
                    continue
                if k == "detail" and str(v).strip() == "Account validation failed." and messages:
                    continue
                is_email_key = str(k).strip().lower() == "email"
                _collect(v, from_email_field=is_email_key)

    for c in candidates:
        _collect(c)

    if not messages and str(exc).strip():
        _add(str(exc).strip())

    return messages or ["Account validation failed."]


class AdminView(ttk.Frame):
    REQ_COLS = (
        ("id", "Req #", 60, "center"),
        ("sku", "SKU", 115, "w"),
        ("name", "Product Name", 210, "w"),
        ("type", "Type", 90, "center"),
        ("qty", "Qty", 65, "center"),
        ("expiry", "Exp. Date", 100, "center"),
        ("by", "Requested By", 110, "center"),
        ("notes", "Remarks", 180, "w"),
        ("status", "Status", 95, "center"),
    )

    INV_COLS = (
        ("sku", "SKU", 110, "w"),
        ("name", "Product Name", 210, "w"),
        ("batch", "Batch #", 120, "w"),
        ("remaining", "Remaining", 85, "center"),
        ("days_left", "Days Left", 85, "center"),
        ("expiry", "Expiry Date", 105, "center"),
        ("tier", "Expiry Tier", 130, "center"),
        ("status", "Status", 100, "center"),
    )

    DISP_COLS = (
        ("id", "Log #", 65, "center"),
        ("sku", "SKU", 110, "w"),
        ("product", "Product Name", 210, "w"),
        ("batch", "Batch #", 120, "w"),
        ("qty", "Disposed Qty", 95, "center"),
        ("by", "Disposed By", 120, "center"),
        ("notes", "Notes", 220, "w"),
    )

    SALE_COLS = (
        ("id", "Receipt #", 90, "center"),
        ("cashier", "Cashier", 120, "w"),
        ("items", "Items Sold", 340, "w"),
        ("total", "Total Amount", 110, "e"),
        ("date", "Date & Time", 160, "center"),
    )

    USER_COLS = (
        ("id", "ID", 60, "center"),
        ("username", "Username", 170, "w"),
        ("role", "Assigned Role", 180, "w"),
        ("email", "Email", 200, "w"),
        ("status", "Account Status", 130, "center"),
    )

    ADJ_COLS = (
        ("id", "ID", 60, "center"),
        ("sku", "SKU", 115, "w"),
        ("product", "Product Name", 210, "w"),
        ("direction", "Direction", 100, "center"),
        ("qty", "Qty", 70, "center"),
        ("reason", "Reason", 170, "w"),
        ("notes", "Notes", 210, "w"),
    )

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self._inv_products = []
        self._inv_label_to_id = {}

        self.stat_vars = {
            "total": tk.StringVar(value="0"),
            "available": tk.StringVar(value="0"),
            "fresh": tk.StringVar(value="0"),
            "near": tk.StringVar(value="0"),
            "expired": tk.StringVar(value="0"),
            "pending": tk.StringVar(value="0"),
        }
        self.req_filter_var = tk.StringVar(value="PENDING")
        self.inv_search_var = tk.StringVar()
        self.inv_status_var = tk.StringVar(value="ALL")
        self.inv_range_var = tk.StringVar(value="all")
        self.inv_sort_var = tk.StringVar(value="nearest_expiry")

        self.new_user_var = tk.StringVar()
        self.new_pass_var = tk.StringVar()
        self.new_confirm_pass_var = tk.StringVar()
        self.new_email_var = tk.StringVar()
        self.new_role_var = tk.StringVar(value="cashier")
        self.pass_feedback_var = tk.StringVar(value="")

        self.adj_product_var = tk.StringVar()
        self.adj_direction_var = tk.StringVar(value="subtract")
        self.adj_reason_var = tk.StringVar(value="Damaged / Spilled")
        self.adj_qty_var = tk.StringVar()
        self.adj_notes_var = tk.StringVar()

        self._build()
        self.refresh_all()

    def _bind_tree_wheel(self, tree):
        def _on_mousewheel(event):
            if event.delta:
                steps = int(-event.delta / 120) or (-1 if event.delta > 0 else 1)
                tree.yview_scroll(steps, "units")
            return "break"

        def _on_linux_up(event):
            tree.yview_scroll(-3, "units")
            return "break"

        def _on_linux_down(event):
            tree.yview_scroll(3, "units")
            return "break"

        tree.bind("<MouseWheel>", _on_mousewheel)
        tree.bind("<Button-4>", _on_linux_up)
        tree.bind("<Button-5>", _on_linux_down)

    def _build(self):
        header = ttk.Frame(self, style="Header.TFrame", padding=(18, 8))
        header.pack(fill="x")

        logo = draw_berdemart_logo(header, bg_color=COLORS.get("primary", "#1B5E20"), size=34)
        logo.pack(side="left", padx=(0, 10))

        title_box = ttk.Frame(header, style="Header.TFrame")
        title_box.pack(side="left")
        ttk.Label(title_box, text="SHELFLIFE — ADMIN COMMAND CENTER", style="Header.TLabel").pack(anchor="w")
        ttk.Label(title_box, text="Stock Request Approvals • FEFO Expiration Oversight • Adjustments • Disposals • Staff",
                  style="HeaderSub.TLabel").pack(anchor="w")

        ttk.Button(header, text="Sign Out", style="Logout.TButton", command=self.app.logout).pack(side="right")
        ttk.Button(header, text="⟳ Refresh Data", command=self.refresh_all).pack(side="right", padx=8)
        ttk.Label(header, text=f"Admin: {self.app.api.user['username']}  ",
                  style="HeaderSub.TLabel", font=("Segoe UI", 10, "bold")).pack(side="right", padx=6)

        kpi_row = ttk.Frame(self, padding=(16, 8, 16, 3))
        kpi_row.pack(fill="x")
        cards = [
            ("TOTAL PRODUCTS", "total", COLORS.get("primary", "#1B5E20")),
            ("FRESH BATCHES", "fresh", "#2E7D32"),
            ("NEAR EXPIRY", "near", "#D97706"),
            ("EXPIRED BATCHES", "expired", COLORS.get("danger", "#B71C1C")),
            ("PENDING REQUESTS", "pending", "#1B5E20"),
        ]
        for idx, (label, key, accent) in enumerate(cards):
            kpi_row.columnconfigure(idx, weight=1, uniform="kpi")
            c = tk.Frame(kpi_row, bg=COLORS["card"], highlightbackground=COLORS["border"], highlightthickness=1)
            c.grid(row=0, column=idx, sticky="nsew", padx=5)
            tk.Frame(c, bg=accent, height=4).pack(fill="x")
            tk.Label(c, text=label, bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=12, pady=(5, 1))
            tk.Label(c, textvariable=self.stat_vars[key], bg=COLORS["card"], fg=accent, font=("Segoe UI", 17, "bold")).pack(anchor="w", padx=12, pady=(0, 6))

        alert_box = tk.Frame(self, bg="#FFFDF7", highlightbackground="#F59E0B", highlightthickness=1, padx=12, pady=5)
        alert_box.pack(fill="x", padx=16, pady=(2, 3))

        tk.Label(alert_box, text="⚠ URGENT EXPIRATION ALERTS (EARLIEST EXPIRING FIRST)",
                 bg="#FFFDF7", fg="#B45309", font=("Segoe UI", 8, "bold")).pack(anchor="w")

        self.urgent_tree = ttk.Treeview(
            alert_box,
            columns=("sku", "name", "batch", "qty", "expiry", "status"),
            show="headings",
            height=1,
            selectmode="browse",
        )
        for col, title, w, anc in [
            ("sku", "SKU", 120, "w"),
            ("name", "Product Name", 240, "w"),
            ("batch", "Batch #", 150, "w"),
            ("qty", "Remaining", 90, "center"),
            ("expiry", "Expiration", 110, "center"),
            ("status", "Status", 110, "center"),
        ]:
            self.urgent_tree.heading(col, text=title)
            self.urgent_tree.column(col, width=w, anchor=anc, stretch=(col == "name"))
        apply_row_tags(self.urgent_tree)
        self._bind_tree_wheel(self.urgent_tree)
        self.urgent_tree.pack(fill="x", pady=(2, 0))

        nb_wrap = ttk.Frame(self, padding=(16, 3, 16, 12))
        nb_wrap.pack(fill="both", expand=True)
        self.nb = ttk.Notebook(nb_wrap)
        self.nb.pack(fill="both", expand=True)

        self.tab_requests = ttk.Frame(self.nb, style="Card.TFrame", padding=10)
        self.tab_inventory = ttk.Frame(self.nb, style="Card.TFrame", padding=10)
        self.tab_adjustment = ttk.Frame(self.nb, style="Card.TFrame", padding=10)
        self.tab_disposals = ttk.Frame(self.nb, style="Card.TFrame", padding=10)
        self.tab_sales = ttk.Frame(self.nb, style="Card.TFrame", padding=10)
        self.tab_users = ttk.Frame(self.nb, style="Card.TFrame", padding=10)

        self.nb.add(self.tab_requests, text="  📋 Stock Requests  ")
        self.nb.add(self.tab_inventory, text="  📦 Expiration & Batches  ")
        self.nb.add(self.tab_adjustment, text="  ⚖️ Stock Adjustment  ")
        self.nb.add(self.tab_disposals, text="  🗑️ Disposal Log  ")
        self.nb.add(self.tab_sales, text="  🧾 Cashier Sales Log  ")
        self.nb.add(self.tab_users, text="  👤 Staff Accounts  ")

        self._build_requests_tab()
        self._build_inventory_tab()
        self._build_adjustment_tab()
        self._build_disposals_tab()
        self._build_sales_tab()
        self._build_users_tab()

    def _build_requests_tab(self):
        top = ttk.Frame(self.tab_requests, style="Card.TFrame")
        top.pack(fill="x", pady=(0, 8))

        ttk.Label(top, text="Filter Status:", style="Card.TLabel", font=("Segoe UI", 10, "bold")).pack(side="left")
        for val, lbl in [("PENDING", "Pending"), ("APPROVED", "Approved"), ("REJECTED", "Rejected"), ("", "All")]:
            ttk.Radiobutton(top, text=lbl, value=val, variable=self.req_filter_var,
                            command=self.load_requests).pack(side="left", padx=8)

        ttk.Button(top, text="✖ Reject Selected", style="Danger.TButton", command=self.reject_selected).pack(side="right", padx=(6, 0))
        ttk.Button(top, text="✔ Approve & Add Stock", style="Accent.TButton", command=self.approve_selected).pack(side="right")

        wrap = ttk.Frame(self.tab_requests, style="Card.TFrame")
        wrap.pack(fill="both", expand=True)
        self.req_tree = ttk.Treeview(wrap, columns=[c[0] for c in self.REQ_COLS], show="headings", selectmode="browse")
        for key, text, width, anchor in self.REQ_COLS:
            self.req_tree.heading(key, text=text)
            self.req_tree.column(key, width=width, anchor=anchor, stretch=(key in ("name", "notes")))
        apply_row_tags(self.req_tree)
        self._bind_tree_wheel(self.req_tree)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.req_tree.yview)
        self.req_tree.configure(yscrollcommand=sb.set)
        self.req_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    def _build_inventory_tab(self):
        bar = ttk.Frame(self.tab_inventory, style="Card.TFrame")
        bar.pack(fill="x", pady=(0, 8))

        ttk.Label(bar, text="Search:", style="Card.TLabel").pack(side="left")
        ent = ttk.Entry(bar, textvariable=self.inv_search_var, width=20)
        ent.pack(side="left", padx=(4, 8))
        ent.bind("<Return>", lambda e: self.load_inventory())

        ttk.Label(bar, text="Window:", style="Card.TLabel").pack(side="left")
        range_cb = ttk.Combobox(
            bar,
            textvariable=self.inv_range_var,
            values=["all", "today", "next_7_days", "this_month", "this_year", "expired"],
            state="readonly",
            width=14,
        )
        range_cb.pack(side="left", padx=(4, 8))
        range_cb.bind("<<ComboboxSelected>>", lambda e: self.load_inventory())

        ttk.Label(bar, text="Sort:", style="Card.TLabel").pack(side="left")
        sort_cb = ttk.Combobox(
            bar,
            textvariable=self.inv_sort_var,
            values=["nearest_expiry", "latest_expiry", "name", "remaining_stock", "status"],
            state="readonly",
            width=16,
        )
        sort_cb.pack(side="left", padx=(4, 8))
        sort_cb.bind("<<ComboboxSelected>>", lambda e: self.load_inventory())

        ttk.Label(bar, text="Status:", style="Card.TLabel").pack(side="left")
        cb = ttk.Combobox(
            bar,
            textvariable=self.inv_status_var,
            values=["ALL", "FRESH", "NEAR_EXPIRY", "EXPIRED"],
            state="readonly",
            width=12,
        )
        cb.pack(side="left", padx=(4, 8))
        cb.bind("<<ComboboxSelected>>", lambda e: self.load_inventory())

        ttk.Button(bar, text="Apply", style="Accent.TButton", command=self.load_inventory).pack(side="left")

        wrap = ttk.Frame(self.tab_inventory, style="Card.TFrame")
        wrap.pack(fill="both", expand=True)
        self.inv_tree = ttk.Treeview(wrap, columns=[c[0] for c in self.INV_COLS], show="headings", selectmode="browse")
        for key, text, width, anchor in self.INV_COLS:
            self.inv_tree.heading(key, text=text)
            self.inv_tree.column(key, width=width, anchor=anchor, stretch=(key == "name"))
        apply_row_tags(self.inv_tree)
        self._bind_tree_wheel(self.inv_tree)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.inv_tree.yview)
        self.inv_tree.configure(yscrollcommand=sb.set)
        self.inv_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    def _build_adjustment_tab(self):
        layout = ttk.Frame(self.tab_adjustment, style="Card.TFrame")
        layout.pack(fill="both", expand=True)
        layout.columnconfigure(0, weight=1, uniform="adj")
        layout.columnconfigure(1, weight=2, uniform="adj")
        layout.rowconfigure(0, weight=1)

        form_box = tk.Frame(layout, bg="#F7F9F8", highlightbackground=COLORS["border"], highlightthickness=1, padx=12, pady=8)
        form_box.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        tk.Label(form_box, text="Manual Stock Adjustment", bg="#F7F9F8", fg=COLORS.get("primary", "#1B5E20"),
                 font=("Segoe UI", 11, "bold")).pack(anchor="w")
        tk.Label(form_box, text="Adjust stock for damaged items, shrinkage, or count corrections.",
                 bg="#F7F9F8", fg=COLORS["muted"], font=("Segoe UI", 8)).pack(anchor="w", pady=(0, 6))

        tk.Label(form_box, text="Product", bg="#F7F9F8", font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.adj_product_cb = ttk.Combobox(form_box, textvariable=self.adj_product_var, state="readonly")
        self.adj_product_cb.pack(fill="x", pady=(1, 5))

        tk.Label(form_box, text="Direction", bg="#F7F9F8", font=("Segoe UI", 8, "bold")).pack(anchor="w")
        dir_cb = ttk.Combobox(form_box, textvariable=self.adj_direction_var,
                              values=["subtract", "add"], state="readonly")
        dir_cb.pack(fill="x", pady=(1, 5))

        tk.Label(form_box, text="Reason", bg="#F7F9F8", font=("Segoe UI", 8, "bold")).pack(anchor="w")
        reason_cb = ttk.Combobox(form_box, textvariable=self.adj_reason_var,
                                 values=["Damaged / Spilled", "Lost / Shrinkage", "Physical Count Correction", "Returned to Shelf"],
                                 state="readonly")
        reason_cb.pack(fill="x", pady=(1, 5))

        tk.Label(form_box, text="Quantity", bg="#F7F9F8", font=("Segoe UI", 8, "bold")).pack(anchor="w")
        ttk.Entry(form_box, textvariable=self.adj_qty_var).pack(fill="x", pady=(1, 5))

        tk.Label(form_box, text="Notes (Optional)", bg="#F7F9F8", font=("Segoe UI", 8, "bold")).pack(anchor="w")
        ttk.Entry(form_box, textvariable=self.adj_notes_var).pack(fill="x", pady=(1, 8))

        ttk.Button(form_box, text="Apply Stock Adjustment", style="Accent.TButton",
                   command=self.apply_stock_adjustment).pack(fill="x", pady=(2, 0))

        list_box = ttk.Frame(layout, style="Card.TFrame")
        list_box.grid(row=0, column=1, sticky="nsew")

        hdr = ttk.Frame(list_box, style="Card.TFrame")
        hdr.pack(fill="x", pady=(0, 6))
        ttk.Label(hdr, text="Adjustment Log", style="Card.TLabel",
                  font=("Segoe UI", 11, "bold")).pack(side="left")

        awrap = ttk.Frame(list_box, style="Card.TFrame")
        awrap.pack(fill="both", expand=True)
        self.adj_tree = ttk.Treeview(awrap, columns=[c[0] for c in self.ADJ_COLS], show="headings", selectmode="browse")
        for key, text, width, anchor in self.ADJ_COLS:
            self.adj_tree.heading(key, text=text)
            self.adj_tree.column(key, width=width, anchor=anchor, stretch=(key in ("product", "notes")))
        self._bind_tree_wheel(self.adj_tree)
        asb = ttk.Scrollbar(awrap, orient="vertical", command=self.adj_tree.yview)
        self.adj_tree.configure(yscrollcommand=asb.set)
        self.adj_tree.pack(side="left", fill="both", expand=True)
        asb.pack(side="right", fill="y")

    def _build_disposals_tab(self):
        top = ttk.Frame(self.tab_disposals, style="Card.TFrame")
        top.pack(fill="x", pady=(0, 8))
        ttk.Label(top, text="Expired & Disposed Stock Log", style="Card.TLabel",
                  font=("Segoe UI", 11, "bold")).pack(side="left")
        ttk.Button(top, text="⟳ Reload Disposals", command=self.load_disposals).pack(side="right")

        wrap = ttk.Frame(self.tab_disposals, style="Card.TFrame")
        wrap.pack(fill="both", expand=True)
        self.disp_tree = ttk.Treeview(wrap, columns=[c[0] for c in self.DISP_COLS], show="headings", selectmode="browse")
        for key, text, width, anchor in self.DISP_COLS:
            self.disp_tree.heading(key, text=text)
            self.disp_tree.column(key, width=width, anchor=anchor, stretch=(key in ("product", "notes")))
        self._bind_tree_wheel(self.disp_tree)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.disp_tree.yview)
        self.disp_tree.configure(yscrollcommand=sb.set)
        self.disp_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    def _build_sales_tab(self):
        wrap = ttk.Frame(self.tab_sales, style="Card.TFrame")
        wrap.pack(fill="both", expand=True)
        self.sale_tree = ttk.Treeview(wrap, columns=[c[0] for c in self.SALE_COLS], show="headings", selectmode="browse")
        for key, text, width, anchor in self.SALE_COLS:
            self.sale_tree.heading(key, text=text)
            self.sale_tree.column(key, width=width, anchor=anchor, stretch=(key == "items"))
        self._bind_tree_wheel(self.sale_tree)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.sale_tree.yview)
        self.sale_tree.configure(yscrollcommand=sb.set)
        self.sale_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    def _update_live_password_feedback(self, *_args):
        pwd = self.new_pass_var.get()
        confirm_pwd = self.new_confirm_pass_var.get()
        uname = self.new_user_var.get().strip()
        email = self.new_email_var.get().strip()

        if not pwd and not confirm_pwd:
            self.pass_feedback_var.set("")
            return

        issues = _evaluate_client_password(pwd, confirm_pwd, uname, email)
        if not issues:
            self.pass_feedback_var.set("✓ Password requirements met.")
            if hasattr(self, "pass_feedback_lbl"):
                self.pass_feedback_lbl.configure(fg="#1B5E20")
        else:
            self.pass_feedback_var.set(" • ".join(issues[:3]))
            if hasattr(self, "pass_feedback_lbl"):
                self.pass_feedback_lbl.configure(fg="#B71C1C")

    def _build_users_tab(self):
        layout = ttk.Frame(self.tab_users, style="Card.TFrame")
        layout.pack(fill="both", expand=True)
        layout.columnconfigure(0, weight=1, uniform="u")
        layout.columnconfigure(1, weight=2, uniform="u")
        layout.rowconfigure(0, weight=1)

        form_box = tk.Frame(layout, bg="#F7F9F8", highlightbackground=COLORS["border"], highlightthickness=1, padx=12, pady=8)
        form_box.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        tk.Label(form_box, text="Create Staff Account", bg="#F7F9F8", fg=COLORS.get("primary", "#1B5E20"),
                 font=("Segoe UI", 11, "bold")).pack(anchor="w")
        tk.Label(form_box, text="Provision login credentials for Web Portal staff.", bg="#F7F9F8",
                 fg=COLORS["muted"], font=("Segoe UI", 8)).pack(anchor="w", pady=(0, 6))

        tk.Label(form_box, text="Assigned Role", bg="#F7F9F8", font=("Segoe UI", 8, "bold")).pack(anchor="w")
        role_cb = ttk.Combobox(form_box, textvariable=self.new_role_var,
                               values=["cashier", "stocking", "admin"], state="readonly")
        role_cb.pack(fill="x", pady=(1, 4))

        tk.Label(form_box, text="Username", bg="#F7F9F8", font=("Segoe UI", 8, "bold")).pack(anchor="w")
        ttk.Entry(form_box, textvariable=self.new_user_var).pack(fill="x", pady=(1, 4))

        tk.Label(form_box, text="Password", bg="#F7F9F8", font=("Segoe UI", 8, "bold")).pack(anchor="w")
        ttk.Entry(form_box, textvariable=self.new_pass_var, show="•").pack(fill="x", pady=(1, 4))

        tk.Label(form_box, text="Confirm Password", bg="#F7F9F8", font=("Segoe UI", 8, "bold")).pack(anchor="w")
        ttk.Entry(form_box, textvariable=self.new_confirm_pass_var, show="•").pack(fill="x", pady=(1, 4))

        self.pass_feedback_lbl = tk.Label(
            form_box,
            textvariable=self.pass_feedback_var,
            bg="#F7F9F8",
            fg="#B71C1C",
            font=("Segoe UI", 8),
            wraplength=260,
            justify="left",
        )
        self.pass_feedback_lbl.pack(anchor="w", pady=(0, 3))

        self.new_user_var.trace_add("write", self._update_live_password_feedback)
        self.new_pass_var.trace_add("write", self._update_live_password_feedback)
        self.new_confirm_pass_var.trace_add("write", self._update_live_password_feedback)
        self.new_email_var.trace_add("write", self._update_live_password_feedback)

        tk.Label(form_box, text="Email (Optional)", bg="#F7F9F8", font=("Segoe UI", 8, "bold")).pack(anchor="w")
        ttk.Entry(form_box, textvariable=self.new_email_var).pack(fill="x", pady=(1, 6))

        ttk.Button(form_box, text="+ Create Staff Account", style="Accent.TButton",
                   command=self.create_staff_account).pack(fill="x", pady=(2, 0))

        list_box = ttk.Frame(layout, style="Card.TFrame")
        list_box.grid(row=0, column=1, sticky="nsew")

        hdr = ttk.Frame(list_box, style="Card.TFrame")
        hdr.pack(fill="x", pady=(0, 6))
        ttk.Label(hdr, text="Registered Web Portal Operators", style="Card.TLabel",
                  font=("Segoe UI", 11, "bold")).pack(side="left")
        ttk.Button(hdr, text="Delete Account", style="Danger.TButton",
                   command=self.delete_selected_user).pack(side="right", padx=(6, 0))
        ttk.Button(hdr, text="Toggle Active / Disabled",
                   command=self.toggle_selected_user).pack(side="right")

        twrap = ttk.Frame(list_box, style="Card.TFrame")
        twrap.pack(fill="both", expand=True)
        self.user_tree = ttk.Treeview(twrap, columns=[c[0] for c in self.USER_COLS], show="headings", selectmode="browse")
        for key, text, width, anchor in self.USER_COLS:
            self.user_tree.heading(key, text=text)
            self.user_tree.column(key, width=width, anchor=anchor, stretch=(key in ("role", "email")))
        self.user_tree.tag_configure("ACTIVE", background="#E8F5E9")
        self.user_tree.tag_configure("DISABLED", background="#FFEBEE")
        self._bind_tree_wheel(self.user_tree)
        usb = ttk.Scrollbar(twrap, orient="vertical", command=self.user_tree.yview)
        self.user_tree.configure(yscrollcommand=usb.set)
        self.user_tree.pack(side="left", fill="both", expand=True)
        usb.pack(side="right", fill="y")

    def _sync_adjustment_product_choices(self):
        try:
            all_prods = self.app.api.list_products()
        except ApiError:
            all_prods = self._inv_products
        labels = []
        mapping = {}
        for p in all_prods:
            lbl = f"{p['name']} ({p['sku']}) — Sellable: {p.get('sellable_quantity', 0)}"
            labels.append(lbl)
            mapping[lbl] = p["id"]
        self._inv_label_to_id = mapping
        self.adj_product_cb["values"] = labels
        if labels and self.adj_product_var.get() not in mapping:
            self.adj_product_var.set(labels[0])

    def load_urgent_alerts(self):
        try:
            batches = self.app.api.list_batches(exp_filter="all", sort="nearest_expiry")
        except ApiError:
            return

        urgent = [
            b for b in (batches or [])
            if int(b.get("quantity_remaining", 0) or 0) > 0
            and str(b.get("status", "")).upper() in ("EXPIRED", "NEAR_EXPIRY")
        ]

        self.urgent_tree.delete(*self.urgent_tree.get_children())
        for b in urgent[:4]:
            st = str(b.get("status", "")).upper()
            self.urgent_tree.insert("", "end", tags=(st,), values=(
                b.get("product_sku") or b.get("sku") or "",
                b.get("product_name") or "",
                b.get("batch_number") or "",
                b.get("quantity_remaining", 0),
                b.get("expiration_date") or "—",
                STATUS_LABEL.get(st, st),
            ))

    def refresh_all(self):
        try:
            summary = self.app.api.get_summary()
            self.stat_vars["total"].set(str(summary.get("total", 0)))
            self.stat_vars["fresh"].set(str(summary.get("fresh", 0)))
            self.stat_vars["near"].set(str(summary.get("near_expiry", 0)))
            self.stat_vars["expired"].set(str(summary.get("expired", 0)))
            self.stat_vars["pending"].set(str(summary.get("pending_requests", 0)))
        except ApiError as exc:
            return self.app.handle_error(exc, "Sync failed", self)

        self.load_urgent_alerts()
        self.load_requests()
        self.load_inventory()
        self.load_disposals()
        self.load_sales()
        self.load_users()

    def load_requests(self):
        try:
            rows = self.app.api.list_stock_requests(status=self.req_filter_var.get())
        except ApiError as exc:
            return self.app.handle_error(exc, "Failed to load requests", self)

        self.req_tree.delete(*self.req_tree.get_children())
        for r in rows:
            req_type = "NEW ITEM" if r.get("is_new_product") else "RESTOCK"
            self.req_tree.insert("", "end", iid=str(r["id"]), tags=(r["status"],), values=(
                f"#{r['id']}", r["sku"], r["product_name"], req_type,
                f"+{r['requested_qty']}", r["expected_expiry_date"],
                r["requested_by_name"], r["notes"] or "—", STATUS_LABEL.get(r["status"], r["status"]),
            ))

    def load_inventory(self):
        status = "" if self.inv_status_var.get() == "ALL" else self.inv_status_var.get()
        try:
            batches = self.app.api.list_batches(
                search=self.inv_search_var.get().strip(),
                status=status,
                exp_filter=self.inv_range_var.get().strip() or "all",
                sort=self.inv_sort_var.get().strip() or "nearest_expiry",
            )
            self._inv_products = self.app.api.list_products()
        except ApiError as exc:
            return self.app.handle_error(exc, "Failed to load batches", self)

        total_remaining = sum(int(b.get("quantity_remaining", 0) or 0) for b in batches)
        self.stat_vars["available"].set(str(total_remaining))

        self.inv_tree.delete(*self.inv_tree.get_children())
        for b in batches:
            st = str(b.get("status", "")).upper()
            days_left = b.get("remaining_days")
            days_txt = f"{days_left}d" if days_left is not None else "—"
            self.inv_tree.insert("", "end", iid=str(b["id"]), tags=(st,), values=(
                b.get("product_sku") or b.get("sku") or "",
                b.get("product_name") or "",
                b.get("batch_number") or "",
                b.get("quantity_remaining", 0),
                days_txt,
                b.get("expiration_date") or "—",
                b.get("expiry_label") or st,
                STATUS_LABEL.get(st, st),
            ))
        self._sync_adjustment_product_choices()

    def load_disposals(self):
        try:
            rows = self.app.api.list_disposals()
        except ApiError as exc:
            return self.app.handle_error(exc, "Failed to load disposals", self)

        self.disp_tree.delete(*self.disp_tree.get_children())
        for d in rows:
            self.disp_tree.insert("", "end", iid=str(d["id"]), values=(
                f"#{d['id']}",
                d.get("sku", ""),
                d.get("product_name", ""),
                d.get("batch_number", ""),
                d.get("quantity_disposed", 0),
                d.get("disposed_by", "System"),
                d.get("notes", ""),
            ))

    def apply_stock_adjustment(self):
        prod_label = self.adj_product_var.get().strip()
        prod_id = self._inv_label_to_id.get(prod_label)
        direction = self.adj_direction_var.get().strip()
        reason = self.adj_reason_var.get().strip()
        notes = self.adj_notes_var.get().strip()

        try:
            qty = int(self.adj_qty_var.get().strip())
        except (ValueError, TypeError):
            qty = 0

        if not prod_id or qty <= 0:
            return messagebox.showerror("Invalid Input", "Select a product and enter a quantity of 1 or more.", parent=self)

        try:
            res = self.app.api.adjust_stock(
                product_id=prod_id,
                direction=direction,
                qty=qty,
                reason=reason,
                notes=notes,
            )
        except ApiError as exc:
            return self.app.handle_error(exc, "Stock adjustment failed", self)

        idx = len(self.adj_tree.get_children()) + 1
        parts = prod_label.split(" (", 1)
        prod_name = parts[0]
        sku = parts[1].split(")", 1)[0] if len(parts) > 1 else ""
        self.adj_tree.insert("", 0, values=(
            f"#{idx}",
            sku,
            prod_name,
            direction.upper(),
            f"-{qty}" if direction == "subtract" else f"+{qty}",
            reason,
            notes or (res.get("detail", "") if isinstance(res, dict) else "—"),
        ))
        self.adj_qty_var.set("")
        self.adj_notes_var.set("")
        messagebox.showinfo("Adjusted", "Stock adjustment applied and inventory updated.", parent=self)
        self.refresh_all()

    def load_sales(self):
        try:
            sales = self.app.api.list_sales()
        except ApiError as exc:
            return self.app.handle_error(exc, "Failed to load sales", self)

        self.sale_tree.delete(*self.sale_tree.get_children())
        for s in sales:
            items_txt = ", ".join(f"{i['quantity']}x {i['product_name']}" for i in s.get("items", []))
            try:
                dt = datetime.fromisoformat(s["created_at"].replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M")
            except (ValueError, KeyError):
                dt = s.get("created_at", "")
            self.sale_tree.insert("", "end", iid=str(s["id"]), values=(
                f"#{s['id']:06d}", s["cashier_name"], items_txt, money(s["total"]), dt,
            ))

    def load_users(self):
        try:
            users = self.app.api.list_users()
        except ApiError as exc:
            return self.app.handle_error(exc, "Failed to load staff users", self)

        self.user_tree.delete(*self.user_tree.get_children())
        for u in users:
            tag = "ACTIVE" if u["is_active"] else "DISABLED"
            self.user_tree.insert("", "end", iid=str(u["id"]), tags=(tag,), values=(
                f"#{u['id']}", u["username"], u["role_display"], u["email"] or "—",
                "Active" if u["is_active"] else "Disabled",
            ))

    def _post_api(self, path: str, payload: dict):
        if hasattr(self.app.api, "post"):
            try:
                return self.app.api.post(path, json=payload)
            except TypeError:
                return self.app.api.post(path, payload)

        for kw in ("data", "payload", "body", "params"):
            try:
                return self.app.api._request("POST", path, **{kw: payload})
            except TypeError:
                continue

        return self.app.api._request("POST", path, payload)

    def create_staff_account(self):
        username = self.new_user_var.get().strip()
        password = self.new_pass_var.get()
        confirm_password = self.new_confirm_pass_var.get()
        role = self.new_role_var.get().strip().lower()
        email = self.new_email_var.get().strip()

        if not username:
            return messagebox.showerror("Missing Fields", "Username is required.", parent=self)
        if len(username) < 4:
            return messagebox.showerror("Invalid Username", "Username must be at least 4 characters long.", parent=self)
        if not password:
            return messagebox.showerror("Missing Fields", "Password is required.", parent=self)
        if not confirm_password:
            return messagebox.showerror("Missing Fields", "Confirm password is required.", parent=self)

        client_issues = _evaluate_client_password(password, confirm_password, username, email)
        if client_issues:
            return messagebox.showerror(
                "Could not create account",
                "\n".join(f"• {msg}" for msg in client_issues),
                parent=self,
            )

        try:
            if role == "admin" and hasattr(self.app.api, "create_admin_account"):
                self.app.api.create_admin_account(
                    username=username,
                    email=email,
                    password=password,
                    confirm_password=confirm_password,
                )
            elif role == "admin":
                self._post_api(
                    "users/create-admin/",
                    {
                        "username": username,
                        "email": email,
                        "password": password,
                        "confirm_password": confirm_password,
                    },
                )
            else:
                try:
                    self.app.api.create_user(
                        username=username,
                        password=password,
                        confirm_password=confirm_password,
                        role=role,
                        email=email,
                    )
                except TypeError:
                    self.app.api.create_user(
                        username=username,
                        password=password,
                        role=role,
                        email=email,
                    )
        except ApiError as exc:
            err_lines = _extract_api_error_lines(exc, role=role)
            return messagebox.showerror(
                "Could not create account",
                "\n".join(f"• {msg}" for msg in err_lines),
                parent=self,
            )
        except Exception as exc:
            return messagebox.showerror(
                "Could not create account",
                f"Unexpected error: {exc}",
                parent=self,
            )

        self.new_user_var.set("")
        self.new_pass_var.set("")
        self.new_confirm_pass_var.set("")
        self.new_email_var.set("")
        self.pass_feedback_var.set("")
        success_msg = (
            "Admin account created successfully!"
            if role == "admin"
            else f"Created {role.upper()} account '{username}'. They can now log in via the Web Portal!"
        )
        messagebox.showinfo("Account Created", success_msg, parent=self)
        self.load_users()

    def toggle_selected_user(self):
        sel = self.user_tree.selection()
        if not sel:
            return messagebox.showinfo("Select Account", "Select a staff account from the list first.", parent=self)
        uid = int(sel[0])
        try:
            res = self.app.api.toggle_user_active(uid)
        except ApiError as exc:
            return self.app.handle_error(exc, "Action failed", self)
        state = "Activated" if res["is_active"] else "Disabled"
        messagebox.showinfo("Updated", f"Account '{res['username']}' is now {state}.", parent=self)
        self.load_users()

    def delete_selected_user(self):
        sel = self.user_tree.selection()
        if not sel:
            return messagebox.showinfo("Select Account", "Select a staff account from the list first.", parent=self)
        uid = int(sel[0])
        vals = self.user_tree.item(sel[0], "values") or ()
        uname = vals[1] if len(vals) > 1 else f"#{uid}"
        if not messagebox.askyesno("Confirm Delete",
                                   f"Delete staff account '{uname}' permanently?",
                                   parent=self):
            return
        try:
            if hasattr(self.app.api, "delete_user"):
                self.app.api.delete_user(uid)
            else:
                self.app.api._request("DELETE", f"users/{uid}/")
        except ApiError as exc:
            return self.app.handle_error(exc, "Delete failed", self)

        messagebox.showinfo("Deleted", f"Staff account '{uname}' deleted.", parent=self)
        self.load_users()

    def approve_selected(self):
        sel = self.req_tree.selection()
        if not sel:
            return messagebox.showinfo("Select Request", "Please select a pending stock request first.", parent=self)
        req_id = int(sel[0])
        if not messagebox.askyesno("Confirm Approval",
                                   f"Approve Stock Request #{req_id} and immediately add batch to live inventory?",
                                   parent=self):
            return
        try:
            self.app.api.approve_stock_request(req_id)
        except ApiError as exc:
            return self.app.handle_error(exc, "Approval failed", self)
        messagebox.showinfo("Approved", f"Stock Request #{req_id} approved! New FEFO batch added to inventory.", parent=self)
        self.refresh_all()

    def reject_selected(self):
        sel = self.req_tree.selection()
        if not sel:
            return messagebox.showinfo("Select Request", "Please select a pending stock request first.", parent=self)
        req_id = int(sel[0])
        if not messagebox.askyesno("Confirm Rejection", f"Reject Stock Request #{req_id}?", parent=self):
            return
        try:
            self.app.api.reject_stock_request(req_id)
        except ApiError as exc:
            return self.app.handle_error(exc, "Rejection failed", self)
        messagebox.showinfo("Rejected", f"Stock Request #{req_id} has been rejected.", parent=self)
        self.refresh_all()



