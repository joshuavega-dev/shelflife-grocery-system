import tkinter as tk
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from tkinter import messagebox, ttk

from api_client import ApiError
from theme import COLORS, STATUS_LABEL, apply_row_tags, money


# ------------------------------------------------------------------ validators
def _int(value, label, minimum=0):
    try:
        n = int(value)
    except ValueError:
        raise ValueError(f"{label} must be a whole number.")
    if n < minimum:
        raise ValueError(f"{label} must be at least {minimum}.")
    return n


def _money(value, label):
    try:
        d = Decimal(value)
    except InvalidOperation:
        raise ValueError(f"{label} must be a number.")
    if d < 0:
        raise ValueError(f"{label} cannot be negative.")
    return str(d)


def _date(value, label):
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"{label} must use the format YYYY-MM-DD.")
    return value


# --------------------------------------------------------------------- dialogs
class FormDialog(tk.Toplevel):
    """Generic modal form. fields: (key, label, default, readonly)."""

    def __init__(self, parent, title, fields, on_save):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=COLORS["card"])
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.on_save = on_save
        self.vars, self.entries = {}, {}

        body = ttk.Frame(self, style="Card.TFrame", padding=22)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=title, style="Title.TLabel").grid(row=0, column=0, columnspan=2, pady=(0, 14), sticky="w")
        first = None
        for i, (key, label, default, readonly) in enumerate(fields, start=1):
            ttk.Label(body, text=label, style="Card.TLabel").grid(row=i, column=0, sticky="w", pady=5)
            var = tk.StringVar(value=str(default))
            entry = ttk.Entry(body, textvariable=var, width=34)
            entry.grid(row=i, column=1, padx=(14, 0), pady=5)
            if readonly:
                entry.state(["disabled"])
            else:
                entry.bind("<Return>", lambda e: self.save())
                first = first or entry
            self.vars[key], self.entries[key] = var, entry

        btns = ttk.Frame(body, style="Card.TFrame")
        btns.grid(row=len(fields) + 1, column=0, columnspan=2, pady=(18, 0), sticky="e")
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(btns, text="Save", style="Accent.TButton", command=self.save).pack(side="right")

        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        root = parent.winfo_toplevel()
        x = root.winfo_rootx() + (root.winfo_width() - self.winfo_width()) // 2
        y = root.winfo_rooty() + (root.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.grab_set()
        (first or self).focus_set()

    def build_payload(self, v):
        raise NotImplementedError

    def save(self):
        values = {k: var.get().strip() for k, var in self.vars.items()}
        try:
            payload = self.build_payload(values)
        except ValueError as exc:
            return messagebox.showerror("Invalid input", str(exc), parent=self)
        if self.on_save(payload, self):
            self.destroy()


class ReceiveDialog(FormDialog):
    """Add New Stock: a new batch (and a new product if the code is unknown)."""

    def __init__(self, parent, on_save, known_products):
        self.known = {p["sku"].upper(): p for p in known_products}
        fields = [
            ("sku", "Product Code", "", False), ("name", "Product Name", "", False),
            ("category", "Category", "", False), ("purchase_price", "Purchase Price (₱)", "", False),
            ("price", "Selling Price (₱)", "", False), ("minimum_stock", "Minimum Stock", "0", False),
            ("batch_number", "Batch No. (blank = auto)", "", False),
            ("quantity_received", "Quantity Received", "", False),
            ("date_received", "Date Received (YYYY-MM-DD)", date.today().isoformat(), False),
            ("expiration_date", "Expiry Date (YYYY-MM-DD)", "", False),
        ]
        super().__init__(parent, "Add New Stock", fields, on_save)
        self.entries["sku"].bind("<FocusOut>", self._autofill)

    def _autofill(self, _event=None):
        p = self.known.get(self.vars["sku"].get().strip().upper())
        if p:  # existing product code: reuse its details
            self.vars["name"].set(p["name"])
            self.vars["category"].set(p["category"])
            self.vars["purchase_price"].set(p["purchase_price"])
            self.vars["price"].set(p["price"])
            self.vars["minimum_stock"].set(p["minimum_stock"])

    def build_payload(self, v):
        if not v["sku"] or not v["name"]:
            raise ValueError("Product Code and Product Name are required.")
        payload = {
            "sku": v["sku"], "name": v["name"], "category": v["category"],
            "purchase_price": _money(v["purchase_price"] or "0", "Purchase price"),
            "price": _money(v["price"], "Selling price"),
            "minimum_stock": _int(v["minimum_stock"] or "0", "Minimum stock"),
            "quantity_received": _int(v["quantity_received"], "Quantity received", 1),
            "date_received": _date(v["date_received"], "Date received"),
            "expiration_date": _date(v["expiration_date"], "Expiry date"),
        }
        if v["batch_number"]:
            payload["batch_number"] = v["batch_number"]
        return payload


class EditBatchDialog(FormDialog):
    def __init__(self, parent, on_save, batch):
        fields = [
            ("batch", "Batch", batch["batch_number"], True),
            ("product", "Product", f"{batch['sku']} - {batch['product_name']}", True),
            ("quantity_remaining", "Stock Quantity", batch["quantity_remaining"], False),
            ("expiration_date", "Expiry Date (YYYY-MM-DD)", batch["expiration_date"], False),
        ]
        super().__init__(parent, "Update Batch", fields, on_save)

    def build_payload(self, v):
        return {"quantity_remaining": _int(v["quantity_remaining"], "Stock quantity"),
                "expiration_date": _date(v["expiration_date"], "Expiry date")}


# ------------------------------------------------------------------- dashboard
class StockingView(ttk.Frame):
    COLUMNS = (
        ("sku", "SKU", 105, "w"), ("name", "Product Name", 215, "w"), ("batch", "Batch", 125, "w"),
        ("category", "Category", 105, "w"), ("price", "Price", 75, "e"), ("stock", "Stock Qty", 70, "center"),
        ("expiry", "Expiry Date", 95, "center"), ("days", "Days Left", 70, "center"),
        ("status", "Status", 95, "center"),
    )

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.batches = {}
        self._search_job = None
        self.status_filter = tk.StringVar(value="All")
        self.search_var = tk.StringVar()
        self._build()
        self.refresh()

    def _build(self):
        header = ttk.Frame(self, style="Header.TFrame", padding=(16, 10))
        header.pack(fill="x")
        ttk.Label(header, text="📦 Stocking Specialist Dashboard", style="Header.TLabel").pack(side="left")
        ttk.Button(header, text="Logout", style="Logout.TButton", command=self.app.logout).pack(side="right")
        ttk.Label(header, text=f"Logged in as {self.app.api.user['username']}   ", style="Header.TLabel",
                  font=("Segoe UI", 10)).pack(side="right")

        kpis = ttk.Frame(self, padding=(16, 14, 16, 4))
        kpis.pack(fill="x")
        self.kpi = {}
        for i, (key, title, color) in enumerate([
            ("total", "Total Products", COLORS["primary"]), ("fresh", "Fresh Batches", COLORS["fresh"]),
            ("near_expiry", "Near Expiry", COLORS["near"]), ("expired", "Expired", COLORS["expired"]),
            ("low_stock", "Low Stock", COLORS["muted"]),
        ]):
            kpis.columnconfigure(i, weight=1, uniform="kpi")
            card = tk.Frame(kpis, bg="white", highlightbackground=COLORS["border"], highlightthickness=1)
            card.grid(row=0, column=i, sticky="ew", padx=6)
            tk.Frame(card, bg=color, height=5).pack(fill="x")
            tk.Label(card, text=title, bg="white", fg=COLORS["muted"], font=("Segoe UI", 10)).pack(pady=(8, 0))
            self.kpi[key] = tk.Label(card, text="–", bg="white", fg=color, font=("Segoe UI", 26, "bold"))
            self.kpi[key].pack(pady=(0, 8))

        bar = ttk.Frame(self, padding=(16, 10, 16, 2))
        bar.pack(fill="x")
        ttk.Label(bar, text="Status:").pack(side="left")
        combo = ttk.Combobox(bar, textvariable=self.status_filter, state="readonly", width=13,
                             values=["All", "Fresh", "Near Expiry", "Expired"])
        combo.pack(side="left", padx=(6, 14))
        combo.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Label(bar, text="Search name / SKU / batch:").pack(side="left")
        entry = ttk.Entry(bar, textvariable=self.search_var, width=26)
        entry.pack(side="left", padx=6)
        entry.bind("<KeyRelease>", self._on_search_key)
        ttk.Button(bar, text="Clear", command=self._clear_search).pack(side="left")
        ttk.Button(bar, text="⟳ Refresh", command=self.refresh).pack(side="left", padx=6)

        actions = ttk.Frame(self, padding=(16, 4, 16, 6))
        actions.pack(fill="x")
        ttk.Button(actions, text="+ Add New Stock", style="Accent.TButton", command=self.add_stock).pack(side="left")
        ttk.Button(actions, text="Update Qty / Expiry", command=self.edit_selected).pack(side="left", padx=6)
        ttk.Button(actions, text="Dispose Selected", command=self.dispose_selected).pack(side="left")
        ttk.Button(actions, text="Delete Record", command=self.delete_selected).pack(side="left", padx=6)
        ttk.Button(actions, text="Dispose All Expired", style="Danger.TButton",
                   command=self.dispose_expired).pack(side="right")

        wrap = ttk.Frame(self, padding=(16, 0, 16, 8))
        wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(wrap, columns=[c[0] for c in self.COLUMNS], show="headings", selectmode="browse")
        for key, text, width, anchor in self.COLUMNS:
            self.tree.heading(key, text=text)
            self.tree.column(key, width=width, anchor=anchor, stretch=(key == "name"))
        apply_row_tags(self.tree)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.edit_selected())

        self.footer = ttk.Label(self, text="", foreground=COLORS["muted"], padding=(16, 0, 16, 8))
        self.footer.pack(fill="x")

    # ----------------------------------------------------------------- data
    def _status_param(self):
        return {"All": None, "Fresh": "FRESH", "Near Expiry": "NEAR_EXPIRY", "Expired": "EXPIRED"}[self.status_filter.get()]

    def _on_search_key(self, _event):
        if self._search_job:
            self.after_cancel(self._search_job)
        self._search_job = self.after(300, self.refresh)

    def _clear_search(self):
        self.search_var.set("")
        self.refresh()

    def refresh(self):
        try:
            batches = self.app.api.list_batches(status=self._status_param(), search=self.search_var.get().strip())
            summary = self.app.api.summary()
        except ApiError as exc:
            self.footer.config(text="⚠ Could not load data.")
            return self.app.handle_error(exc, "Load failed", self)
        self.batches = {b["id"]: b for b in batches}
        self.tree.delete(*self.tree.get_children())
        for b in batches:
            self.tree.insert("", "end", iid=str(b["id"]), tags=(b["status"],), values=(
                b["sku"], b["product_name"], b["batch_number"], b["category"], money(b["price"]),
                b["quantity_remaining"], b["expiration_date"], b["days_remaining"],
                STATUS_LABEL.get(b["status"], b["status"])))
        for key, label in self.kpi.items():
            label.config(text=str(summary.get(key, 0)))
        self.footer.config(text=f"Showing {len(batches)} batch(es) with stock. Fresh/Near/Expired cards count batches; "
                                "Low Stock counts products below minimum sellable stock.")

    def _selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Select a batch", "Please select a row in the table first.", parent=self)
            return None
        return self.batches.get(int(sel[0]))

    # ----------------------------------------------------------------- CRUD
    def add_stock(self):
        try:
            known = self.app.api.list_products()
        except ApiError as exc:
            return self.app.handle_error(exc, "Load failed", self)

        def save(payload, dialog):
            try:
                self.app.api.receive_stock(payload)
            except ApiError as exc:
                self.app.handle_error(exc, "Could not add stock", dialog)
                return False
            self.refresh()
            return True
        ReceiveDialog(self, save, known)

    def edit_selected(self):
        batch = self._selected()
        if not batch:
            return

        def save(payload, dialog):
            try:
                self.app.api.update_batch(batch["id"], payload)
            except ApiError as exc:
                self.app.handle_error(exc, "Could not update batch", dialog)
                return False
            self.refresh()
            return True
        EditBatchDialog(self, save, batch)

    def dispose_selected(self):
        batch = self._selected()
        if not batch:
            return
        if not messagebox.askyesno(
                "Dispose batch", f"Dispose of all {batch['quantity_remaining']} unit(s) in {batch['batch_number']}?\n"
                "The disposal is recorded in the stock history.", icon="warning", parent=self):
            return
        try:
            self.app.api.dispose_batch(batch["id"])
        except ApiError as exc:
            return self.app.handle_error(exc, "Dispose failed", self)
        self.refresh()

    def delete_selected(self):
        batch = self._selected()
        if not batch:
            return
        if not messagebox.askyesno(
                "Delete record", f"Permanently delete batch {batch['batch_number']}?\n"
                "Use this only to fix data-entry mistakes; use Dispose for real waste.", icon="warning", parent=self):
            return
        try:
            self.app.api.delete_batch(batch["id"])
        except ApiError as exc:
            return self.app.handle_error(exc, "Delete failed", self)
        self.refresh()

    def dispose_expired(self):
        text = self.kpi["expired"].cget("text")
        if not text.isdigit() or int(text) == 0:
            return messagebox.showinfo("Dispose expired", "There are no expired batches in stock.", parent=self)
        if not messagebox.askyesno("Dispose all expired", f"Dispose of all {text} expired batch(es)?\n"
                                   "Disposals are recorded in the stock history.", icon="warning", parent=self):
            return
        try:
            r = self.app.api.dispose_expired()
        except ApiError as exc:
            return self.app.handle_error(exc, "Dispose failed", self)
        messagebox.showinfo("Done", f"Disposed {r.get('disposed_units', 0)} unit(s) from "
                                    f"{r.get('disposed_batches', 0)} batch(es).", parent=self)
        self.refresh()
