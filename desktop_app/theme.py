"""Shared colors, ttk styling and small formatting helpers for BerdeMart Admin Terminal."""
from decimal import Decimal, InvalidOperation
from tkinter import ttk

COLORS = {
    "bg": "#F4F6F5",
    "card": "#FFFFFF",
    "border": "#D5DDD7",
    "primary": "#1B5E20",
    "primary_mid": "#2E7D32",
    "primary_dark": "#144718",
    "accent_light": "#A5D6A7",
    "danger": "#C62828",
    "danger_dark": "#9E1C1C",
    "text": "#18221B",
    "muted": "#5A695E",
    "fresh": "#1B5E20",
    "near": "#9A5B00",
    "expired": "#B71C1C",
}

ROW_COLORS = {
    "FRESH": "#E8F5E9",
    "NEAR_EXPIRY": "#FFF8E1",
    "EXPIRED": "#FFEBEE",
    "PENDING": "#FFF8E1",
    "APPROVED": "#E8F5E9",
    "REJECTED": "#FFEBEE",
}

STATUS_LABEL = {
    "FRESH": "Fresh",
    "NEAR_EXPIRY": "Near Expiry",
    "EXPIRED": "Expired",
    "NO_STOCK": "No Stock",
    "PENDING": "Pending",
    "APPROVED": "Approved",
    "REJECTED": "Rejected",
}

FONT = ("Segoe UI", 10)
FONT_BOLD = ("Segoe UI", 10, "bold")
FONT_TITLE = ("Segoe UI", 17, "bold")


def setup_style(root):
    root.configure(bg=COLORS["bg"])
    style = ttk.Style(root)
    style.theme_use("clam")

    style.configure(".", font=FONT, background=COLORS["bg"], foreground=COLORS["text"])
    style.configure("TFrame", background=COLORS["bg"])
    style.configure("Card.TFrame", background=COLORS["card"])
    style.configure("Header.TFrame", background=COLORS["primary"])
    style.configure("Header.TLabel", background=COLORS["primary"], foreground="white", font=("Segoe UI", 13, "bold"))
    style.configure("HeaderSub.TLabel", background=COLORS["primary"], foreground=COLORS["accent_light"], font=("Segoe UI", 9))
    style.configure("TLabel", background=COLORS["bg"])
    style.configure("Card.TLabel", background=COLORS["card"])
    style.configure("Title.TLabel", font=FONT_TITLE, foreground=COLORS["primary"], background=COLORS["card"])
    style.configure("Muted.TLabel", foreground=COLORS["muted"], background=COLORS["card"])
    style.configure("Error.TLabel", foreground=COLORS["danger"], background=COLORS["card"])

    style.configure("TButton", padding=(11, 6), font=FONT)
    style.configure("Accent.TButton", background=COLORS["primary_mid"], foreground="white", font=FONT_BOLD)
    style.map("Accent.TButton", background=[("active", COLORS["primary"]), ("disabled", "#9CA3AF")])
    style.configure("Danger.TButton", background=COLORS["danger"], foreground="white", font=FONT_BOLD)
    style.map("Danger.TButton", background=[("active", COLORS["danger_dark"])])
    style.configure("Logout.TButton", padding=(10, 4))

    style.configure("TNotebook", background=COLORS["bg"], borderwidth=0)
    style.configure("TNotebook.Tab", padding=(14, 7), font=FONT_BOLD)
    style.map("TNotebook.Tab", background=[("selected", COLORS["card"])], foreground=[("selected", COLORS["primary"])])

    style.configure("Treeview", rowheight=30, font=FONT, fieldbackground="white", borderwidth=0)
    style.configure("Treeview.Heading", font=FONT_BOLD, background="#E9EFEA", foreground=COLORS["text"], padding=6)
    style.map("Treeview", background=[("selected", COLORS["primary_mid"])], foreground=[("selected", "white")])

    for option in ("foreground", "background"):
        current = [e for e in style.map("Treeview", query_opt=option) if e[:2] != ("!disabled", "!selected")]
        style.map("Treeview", **{option: current})
    return style


def apply_row_tags(tree):
    for status, color in ROW_COLORS.items():
        tree.tag_configure(status, background=color)


def money(value, symbol="₱"):
    try:
        return f"{symbol}{Decimal(str(value)):,.2f}"
    except (InvalidOperation, ValueError):
        return f"{symbol}0.00"