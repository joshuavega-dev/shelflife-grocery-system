import tkinter as tk
from datetime import datetime
from decimal import Decimal
from tkinter import messagebox, ttk

from api_client import ApiError
from theme import COLORS, STATUS_LABEL, apply_row_tags, money

RECEIPT_WIDTH = 42


def build_receipt(sale):
    w = RECEIPT_WIDTH
    try:
        when = datetime.fromisoformat(sale["created_at"].replace("Z", "+00:00")).astimezone()
        when_text = when.strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, KeyError):
        when_text = sale.get("created_at", "")
    lines = [
        "GROCERY MART".center(w), "Official Receipt".center(w), "=" * w,
        f"Receipt #: {sale['id']:06d}", f"Date     : {when_text}",
        f"Cashier  : {sale['cashier_name']} (ID {sale['cashier_id']})", "-" * w,
    ]
    for item in sale["items"]:
        lines.append(item["product_name"][:w])
        left = f"  {item['quantity']} x {money(item['unit_price'], 'PHP ')}"
        lines.append(left + money(item["subtotal"], "PHP ").rjust(w - len(left)))
    lines += ["-" * w, ("TOTAL" + money(sale["total"], "PHP ").rjust(w - 5)), "=" * w,
              "Thank you for shopping with us!".center(w)]
    return "\n".join(lines)


class CashierView(ttk.Frame):
    P_COLS = (("sku", "SKU", 80, "w"), ("name", "Product", 190, "w"), ("price", "Price", 80, "e"),
              ("stock", "Stock", 55, "center"), ("expiry", "Expiry", 95, "center"), ("status", "Status", 95, "center"))
    C_COLS = (("sku", "SKU", 75, "w"), ("name", "Product", 170, "w"), ("qty", "Qty", 45, "center"),
              ("price", "Price", 80, "e"), ("sub", "Subtotal", 95, "e"))

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.products = {}
        self.cart = {}  # product_id -> {"product": dict, "qty": int}
        self.search_var = tk.StringVar()
        self.qty_var = tk.IntVar(value=1)
        self.total_var = tk.StringVar(value=money(0))
        self._search_job = None
        self._build()
        self.load_products()

    def _build(self):
        header = ttk.Frame(self, style="Header.TFrame", padding=(16, 10))
        header.pack(fill="x")
        ttk.Label(header, text="🧾 Cashier POS", style="Header.TLabel").pack(side="left")
        ttk.Button(header, text="Logout", style="Logout.TButton", command=self.logout).pack(side="right")
        ttk.Label(header, text=f"Cashier: {self.app.api.user['username']}   ", style="Header.TLabel",
                  font=("Segoe UI", 10)).pack(side="right")

        body = ttk.Frame(self, padding=14)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3, uniform="c")
        body.columnconfigure(1, weight=2, uniform="c")
        body.rowconfigure(0, weight=1)

        # ---- left: product lookup
        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        bar = ttk.Frame(left)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="Search name / SKU:").pack(side="left")
        entry = ttk.Entry(bar, textvariable=self.search_var, width=28)
        entry.pack(side="left", padx=6)
        entry.bind("<KeyRelease>", self._on_search_key)
        entry.focus_set()
        ttk.Button(bar, text="⟳", width=3, command=self.load_products).pack(side="left")

        wrap = ttk.Frame(left)
        wrap.pack(fill="both", expand=True)
        self.ptree = ttk.Treeview(wrap, columns=[c[0] for c in self.P_COLS], show="headings", selectmode="browse")
        for key, text, width, anchor in self.P_COLS:
            self.ptree.heading(key, text=text)
            self.ptree.column(key, width=width, anchor=anchor, stretch=(key == "name"))
        apply_row_tags(self.ptree)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.ptree.yview)
        self.ptree.configure(yscrollcommand=sb.set)
        self.ptree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.ptree.bind("<Double-1>", lambda e: self.add_to_cart())
        self.ptree.bind("<Return>", lambda e: self.add_to_cart())

        add = ttk.Frame(left)
        add.pack(fill="x", pady=(8, 0))
        ttk.Label(add, text="Quantity:").pack(side="left")
        ttk.Spinbox(add, from_=1, to=9999, textvariable=self.qty_var, width=6).pack(side="left", padx=6)
        ttk.Button(add, text="Add to Cart ➜", style="Accent.TButton", command=self.add_to_cart).pack(side="left", padx=6)
        ttk.Label(add, text="Expired items cannot be sold.", foreground=COLORS["expired"]).pack(side="right")

        # ---- right: cart
        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        ttk.Label(right, text="Cart", font=("Segoe UI", 13, "bold")).pack(anchor="w", pady=(0, 8))
        cwrap = ttk.Frame(right)
        cwrap.pack(fill="both", expand=True)
        self.ctree = ttk.Treeview(cwrap, columns=[c[0] for c in self.C_COLS], show="headings", selectmode="browse")
        for key, text, width, anchor in self.C_COLS:
            self.ctree.heading(key, text=text)
            self.ctree.column(key, width=width, anchor=anchor, stretch=(key == "name"))
        apply_row_tags(self.ctree)
        csb = ttk.Scrollbar(cwrap, orient="vertical", command=self.ctree.yview)
        self.ctree.configure(yscrollcommand=csb.set)
        self.ctree.pack(side="left", fill="both", expand=True)
        csb.pack(side="right", fill="y")
        self.ctree.bind("<Delete>", lambda e: self.remove_selected())

        row = ttk.Frame(right)
        row.pack(fill="x", pady=8)
        ttk.Button(row, text="Remove Selected", command=self.remove_selected).pack(side="left")
        ttk.Button(row, text="Clear Cart", command=self.clear_cart).pack(side="left", padx=6)

        tot = ttk.Frame(right)
        tot.pack(fill="x")
        ttk.Label(tot, text="TOTAL", font=("Segoe UI", 12, "bold")).pack(side="left")
        ttk.Label(tot, textvariable=self.total_var, style="Total.TLabel").pack(side="right")
        self.checkout_btn = ttk.Button(right, text="Checkout", style="Accent.TButton", command=self.checkout)
        self.checkout_btn.pack(fill="x", pady=(10, 0), ipady=6)

    # ----------------------------------------------------------------- data
    def logout(self):
        if self.cart and not messagebox.askyesno("Logout", "The cart is not empty and will be discarded. Log out?",
                                                 parent=self):
            return
        self.app.logout()

    def _on_search_key(self, _event):
        if self._search_job:
            self.after_cancel(self._search_job)
        self._search_job = self.after(300, self.load_products)

    def load_products(self):
        try:
            products = self.app.api.list_products(search=self.search_var.get().strip(), available=True)
        except ApiError as exc:
            return self.app.handle_error(exc, "Load failed", self)
        self.products = {p["id"]: p for p in products}
        self.ptree.delete(*self.ptree.get_children())
        for p in products:
            self.ptree.insert("", "end", iid=str(p["id"]), tags=(p["status"],), values=(
                p["sku"], p["name"], money(p["price"]), p["sellable_quantity"], p["expiry_date"],
                STATUS_LABEL.get(p["status"], p["status"])))

    # ----------------------------------------------------------------- cart
    def add_to_cart(self):
        sel = self.ptree.selection()
        if not sel:
            return messagebox.showinfo("Select a product", "Please select a product first.", parent=self)
        product = self.products[int(sel[0])]
        try:
            qty = int(self.qty_var.get())
        except (tk.TclError, ValueError):
            return messagebox.showerror("Invalid quantity", "Quantity must be a whole number.", parent=self)
        if qty <= 0:
            return messagebox.showerror("Invalid quantity", "Quantity must be at least 1.", parent=self)

        if product["status"] == "EXPIRED":
            return messagebox.showerror(
                "Expired product blocked",
                f"'{product['name']}' EXPIRED on {product['expiry_date']}.\nExpired items cannot be sold.",
                parent=self)

        in_cart = self.cart.get(product["id"], {}).get("qty", 0)
        if in_cart + qty > product["sellable_quantity"]:
            return messagebox.showerror(
                "Insufficient stock",
                f"Only {product['stock_quantity']} in stock ({in_cart} already in cart).", parent=self)

        if product["status"] == "NEAR_EXPIRY":
            messagebox.showwarning(
                "Caution: near expiry",
                f"'{product['name']}' expires on {product['expiry_date']} "
                f"({product['days_remaining']} day(s) left).\nInform the customer.", parent=self)

        entry = self.cart.setdefault(product["id"], {"product": product, "qty": 0})
        entry["product"] = product
        entry["qty"] += qty
        self.qty_var.set(1)
        self.render_cart()

    def render_cart(self):
        self.ctree.delete(*self.ctree.get_children())
        total = Decimal("0")
        for pid, e in self.cart.items():
            p, qty = e["product"], e["qty"]
            sub = Decimal(p["price"]) * qty
            total += sub
            self.ctree.insert("", "end", iid=str(pid), tags=(p["status"],),
                              values=(p["sku"], p["name"], qty, money(p["price"]), money(sub)))
        self.total_var.set(money(total))

    def remove_selected(self):
        sel = self.ctree.selection()
        if sel:
            self.cart.pop(int(sel[0]), None)
            self.render_cart()

    def clear_cart(self):
        if self.cart and messagebox.askyesno("Clear cart", "Remove all items from the cart?", parent=self):
            self.cart.clear()
            self.render_cart()

    # ------------------------------------------------------------- checkout
    def checkout(self):
        if not self.cart:
            return messagebox.showinfo("Empty cart", "Add at least one item before checkout.", parent=self)
        expired = [e["product"]["name"] for e in self.cart.values() if e["product"]["status"] == "EXPIRED"]
        if expired:
            return messagebox.showerror("Expired product blocked",
                                        "Remove expired items before checkout:\n- " + "\n- ".join(expired), parent=self)
        near = [e["product"]["name"] for e in self.cart.values() if e["product"]["status"] == "NEAR_EXPIRY"]
        if near and not messagebox.askyesno(
                "Caution: near-expiry items",
                "The cart contains near-expiry items:\n- " + "\n- ".join(near) + "\n\nProceed with checkout?",
                icon="warning", parent=self):
            return

        items = [{"product_id": pid, "quantity": e["qty"]} for pid, e in self.cart.items()]
        self.checkout_btn.state(["disabled"])
        try:
            sale = self.app.api.checkout(items)
        except ApiError as exc:
            self.checkout_btn.state(["!disabled"])
            if exc.status == 400 and exc.errors:
                messagebox.showerror("Checkout rejected", "\n".join(exc.errors), parent=self)
                self.load_products()  # stock / expiry may have changed
                return
            return self.app.handle_error(exc, "Checkout failed", self)
        self.checkout_btn.state(["!disabled"])
        self.cart.clear()
        self.render_cart()
        self.load_products()
        self.show_receipt(sale)

    def show_receipt(self, sale):
        text = build_receipt(sale)
        win = tk.Toplevel(self)
        win.title(f"Receipt #{sale['id']:06d}")
        win.transient(self.winfo_toplevel())
        win.configure(bg=COLORS["card"])
        box = tk.Text(win, width=RECEIPT_WIDTH + 2, height=min(max(text.count("\n") + 3, 14), 32),
                      font=("Courier New", 10), relief="flat", padx=12, pady=12)
        box.insert("1.0", text)
        box.config(state="disabled")
        box.pack(padx=12, pady=(12, 6))

        def copy():
            win.clipboard_clear()
            win.clipboard_append(text)

        row = ttk.Frame(win, style="Card.TFrame")
        row.pack(pady=(0, 12))
        ttk.Button(row, text="Copy", command=copy).pack(side="left", padx=4)
        ttk.Button(row, text="Close", style="Accent.TButton", command=win.destroy).pack(side="left", padx=4)
        win.bind("<Escape>", lambda e: win.destroy())
        win.grab_set()
