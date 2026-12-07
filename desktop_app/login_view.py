import tkinter as tk
from tkinter import messagebox, ttk

from api_client import ApiError
from theme import COLORS


def draw_berdemart_logo(parent, bg_color=COLORS["card"], size=44):
    canvas = tk.Canvas(parent, width=size, height=size, bg=bg_color, highlightthickness=0, bd=0)
    pad = max(3, int(size * 0.08))
    w = size - pad * 2
    h = size - pad * 2

    primary = COLORS.get("primary", "#1B5E20")
    primary_light = COLORS.get("primary_light", "#2E7D32")

    # Basket body
    top_y = pad + int(h * 0.34)
    bot_y = pad + h - 2
    left_x = pad + 2
    right_x = pad + w - 2
    canvas.create_polygon(
        left_x, top_y,
        right_x, top_y,
        right_x - int(w * 0.08), bot_y,
        left_x + int(w * 0.08), bot_y,
        fill=primary_light,
        outline=primary,
        width=2,
    )

    # Basket handle
    hx1 = pad + int(w * 0.28)
    hx2 = pad + int(w * 0.72)
    hy1 = pad + int(h * 0.08)
    hy2 = top_y + int(h * 0.10)
    canvas.create_arc(hx1, hy1, hx2, hy2, start=0, extent=180, style="arc", outline=primary, width=2)

    # Subtle shelf / leaf accent inside basket
    cx = size // 2
    cy = (top_y + bot_y) // 2
    r = max(3, int(size * 0.11))
    canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#E8F5E9", outline="")
    return canvas


class LoginView(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="Bg.TFrame")
        self.app = app
        self.username_var = tk.StringVar()
        self.password_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Sign in with your Django admin account.")
        self._build()

    def _build(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        outer = ttk.Frame(self, style="Bg.TFrame", padding=24)
        outer.grid(row=0, column=0, sticky="nsew")
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(0, weight=1)

        card = tk.Frame(
            outer,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=36,
            pady=32,
        )
        card.grid(row=0, column=0)

        # Top green accent bar inside card
        tk.Frame(card, bg=COLORS["primary"], height=4).pack(fill="x", pady=(0, 18))

        brand_row = tk.Frame(card, bg=COLORS["card"])
        brand_row.pack(fill="x", pady=(0, 14))

        logo = draw_berdemart_logo(brand_row, bg_color=COLORS["card"], size=44)
        logo.pack(side="left", padx=(0, 12))

        title_col = tk.Frame(brand_row, bg=COLORS["card"])
        title_col.pack(side="left", fill="x", expand=True)
        tk.Label(
            title_col,
            text="SHELFLIFE",
            bg=COLORS["card"],
            fg=COLORS["primary"],
            font=("Segoe UI", 17, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text="Admin Home • Inventory & Stock Approval",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=("Segoe UI", 9),
        ).pack(anchor="w")

        ttk.Separator(card, orient="horizontal").pack(fill="x", pady=(2, 18))

        tk.Label(
            card,
            text="Adminoy Username",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w")

        u_entry = ttk.Entry(card, textvariable=self.username_var, width=36)
        u_entry.pack(fill="x", pady=(5, 14), ipady=3)
        u_entry.focus_set()

        tk.Label(
            card,
            text="Password",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w")

        p_entry = ttk.Entry(card, textvariable=self.password_var, show="•", width=36)
        p_entry.pack(fill="x", pady=(5, 20), ipady=3)

        u_entry.bind("<Return>", lambda e: p_entry.focus_set())
        p_entry.bind("<Return>", lambda e: self.submit())

        self.login_btn = ttk.Button(
            card,
            text="Sign In to ShelfLife Admin",
            style="Accent.TButton",
            command=self.submit,
        )
        self.login_btn.pack(fill="x", ipady=4)

        self.status_lbl = tk.Label(
            card,
            textvariable=self.status_var,
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=("Segoe UI", 8),
            pady=12,
        )
        self.status_lbl.pack(anchor="w")

    def submit(self):
        username = self.username_var.get().strip()
        password = self.password_var.get()
        if not username or not password:
            self.status_var.set("Please enter both superuser username and password.")
            return messagebox.showwarning("Missing Credentials", "Enter both admin username and password.", parent=self)

        self.login_btn.state(["disabled"])
        self.status_var.set("Signing in...")
        self.update_idletasks()

        try:
            user = self.app.api.login(username, password)
        except ApiError as exc:
            self.login_btn.state(["!disabled"])
            self.status_var.set("Sign in failed. Check your credentials or server connection.")
            return self.app.handle_error(exc, "Sign In Failed", self)

        role = user.get("role")
        if not (user.get("is_superuser") or role == "admin"):
            self.app.api.logout()
            self.login_btn.state(["!disabled"])
            self.status_var.set("Access denied: Admin / Superuser account required.")
            return messagebox.showerror(
                "Access Denied",
                "This desktop terminal is for Admin / Superuser accounts only.\n"
                "Cashier and Stocking staff must sign in via the Web Portal.",
                parent=self,
            )

        self.app.on_logged_in()