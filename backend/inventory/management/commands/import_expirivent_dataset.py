from collections import Counter
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from inventory.dataset_parser import SECTIONS, parse_sections
from inventory.models import Batch, Product, StockMovement

DEFAULT_FILE = Path(__file__).resolve().parents[2] / "data" / "expirivent_dataset.txt"

# 8 batches na siguradong magiging EXPIRED (expiration_date bago ang 2026-12-02)
# Format: (sku, name, category, description, buy_price, sell_price, min_stock, batch_no, qty, received_date, exp_date)
EXTRA_EXPIRED_SAMPLES = [
    (
        "PH-BEVERAGE-003",
        "Del Monte Pineapple Juice 1L",
        "Juices",
        "Expired batch sample",
        Decimal("75.00"),
        Decimal("95.00"),
        5,
        "PH-BEVERAGE-003-B02",
        17,
        date(2026, 9, 1),
        date(2026, 11, 18),
    ),
    (
        "PH-BEVERAGE-003",
        "Del Monte Pineapple Juice 1L",
        "Juices",
        "Expired batch sample",
        Decimal("75.00"),
        Decimal("95.00"),
        5,
        "PH-BEVERAGE-003-B03",
        22,
        date(2026, 9, 2),
        date(2026, 11, 20),
    ),
    (
        "PH-COND-003",
        "Jufran Banana Ketchup 320g",
        "Condiments",
        "Expired batch sample",
        Decimal("30.00"),
        Decimal("42.00"),
        5,
        "PH-COND-003-B01",
        20,
        date(2026, 8, 25),
        date(2026, 11, 15),
    ),
    (
        "PH-MEAT-006",
        "Beef Chuck Cubes 1kg",
        "Meat",
        "Expired batch sample",
        Decimal("310.00"),
        Decimal("380.00"),
        3,
        "PH-MEAT-006-B01",
        11,
        date(2026, 10, 1),
        date(2026, 11, 22),
    ),
    (
        "PH-MEAT-003",
        "Pork Belly (Liempo) 1kg",
        "Meat",
        "Expired batch sample",
        Decimal("235.00"),
        Decimal("290.00"),
        3,
        "PH-MEAT-003-B01",
        16,
        date(2026, 10, 2),
        date(2026, 11, 24),
    ),
    (
        "PH-DAIRY-001",
        "Alaska Evaporated Milk 370ml",
        "Dairy",
        "Expired batch sample",
        Decimal("35.00"),
        Decimal("46.00"),
        5,
        "PH-DAIRY-001-B01",
        24,
        date(2026, 9, 1),
        date(2026, 11, 12),
    ),
    (
        "PH-MEAT-001",
        "Chicken Leg Quarter 1kg",
        "Meat",
        "Expired batch sample",
        Decimal("145.00"),
        Decimal("185.00"),
        3,
        "PH-MEAT-001-B01",
        18,
        date(2026, 10, 4),
        date(2026, 11, 25),
    ),
    (
        "PH-CANNED-001",
        "Purefoods Corned Beef 150g",
        "Cans",
        "Expired batch sample",
        Decimal("52.00"),
        Decimal("68.00"),
        5,
        "PH-CANNED-001-EXP8",
        14,
        date(2026, 9, 5),
        date(2026, 11, 10),
    ),
]


class Command(BaseCommand):
    help = ("Import products, batches and history from the Expirivent plain-text dataset. "
            "Repeatable: existing products/batches/history are kept and never duplicated. "
            "Creates no user accounts.")

    def add_arguments(self, parser):
        parser.add_argument("--file", help=f"Dataset path (default: {DEFAULT_FILE})")
        parser.add_argument(
            "--no-extra-expired",
            action="store_true",
            help="Skip loading EXTRA_EXPIRED_SAMPLES defined in this command.",
        )

    def handle(self, *args, **opts):
        path = Path(opts["file"]) if opts.get("file") else DEFAULT_FILE
        if not path.exists():
            raise CommandError(f"Dataset file not found: {path}")
        sections = parse_sections(path.read_text(encoding="utf-8"))
        self.stats = Counter()
        with transaction.atomic():
            self.load_products(sections["PRODUCTS"])
            self.load_batches(sections["BATCHES"])
            self.load_history(sections["HISTORY"])
            if not opts.get("no_extra_expired"):
                self.load_extra_expired_samples()
        s = self.stats
        self.stdout.write(self.style.SUCCESS(
            f"Products: {s['product_new']} new, {s['product_old']} existing | "
            f"Batches: {s['batch_new']} new, {s['batch_old']} existing | "
            f"History: {s['move_new']} new, {s['move_old']} existing | Skipped rows: {s['skipped']}"))

    # ---------------------------------------------------------------- helpers
    def _rows(self, name, rows):
        for line_no, parts in rows:
            if len(parts) != SECTIONS[name]:
                self._skip(name, line_no, f"expected {SECTIONS[name]} fields, found {len(parts)}")
                continue
            yield line_no, parts

    def _skip(self, name, line_no, reason):
        self.stats["skipped"] += 1
        self.stderr.write(self.style.WARNING(f"[{name} line {line_no}] skipped: {reason}"))

    # --------------------------------------------------------------- sections
    def load_products(self, rows):
        for line_no, (code, name, category, desc, buy, sell, minimum) in self._rows("PRODUCTS", rows):
            try:
                defaults = {"name": name, "category": category, "description": desc,
                            "purchase_price": Decimal(buy), "price": Decimal(sell),
                            "minimum_stock": int(minimum)}
            except (InvalidOperation, ValueError):
                self._skip("PRODUCTS", line_no, "invalid number")
                continue
            _, created = Product.objects.get_or_create(sku=code, defaults=defaults)
            self.stats["product_new" if created else "product_old"] += 1

    def load_batches(self, rows):
        for line_no, (code, number, qty, received, expires) in self._rows("BATCHES", rows):
            product = Product.objects.filter(sku=code).first()
            if product is None:
                self._skip("BATCHES", line_no, f"unknown product {code}")
                continue
            try:
                qty = int(qty)
                defaults = {"product": product, "quantity_received": qty, "quantity_remaining": qty,
                            "date_received": datetime.strptime(received, "%Y-%m-%d").date(),
                            "expiration_date": datetime.strptime(expires, "%Y-%m-%d").date()}
            except ValueError:
                self._skip("BATCHES", line_no, "invalid number or date (use YYYY-MM-DD)")
                continue
            _, created = Batch.objects.get_or_create(batch_number=number, defaults=defaults)
            self.stats["batch_new" if created else "batch_old"] += 1

    def load_extra_expired_samples(self):
        # Ina-update natin ang expiration_date kahit existing batch_number na siya sa DB
        # para siguradong maging EXPIRED (bago ang 2026-12-02).
        for sku, name, category, desc, buy, sell, min_stock, batch_no, qty, received_dt, exp_dt in EXTRA_EXPIRED_SAMPLES:
            product, prod_created = Product.objects.get_or_create(
                sku=sku,
                defaults={
                    "name": name,
                    "category": category,
                    "description": desc,
                    "purchase_price": buy,
                    "price": sell,
                    "minimum_stock": min_stock,
                },
            )
            self.stats["product_new" if prod_created else "product_old"] += 1

            batch, batch_created = Batch.objects.get_or_create(
                batch_number=batch_no,
                defaults={
                    "product": product,
                    "quantity_received": qty,
                    "quantity_remaining": qty,
                    "date_received": received_dt,
                    "expiration_date": exp_dt,
                },
            )
            if not batch_created:
                batch.product = product
                if batch.quantity_remaining <= 0:
                    batch.quantity_remaining = qty
                batch.expiration_date = exp_dt
                batch.save(update_fields=["product", "quantity_remaining", "expiration_date"])
            self.stats["batch_new" if batch_created else "batch_old"] += 1

    def load_history(self, rows):
        for line_no, (rtype, code, number, qty, notes) in self._rows("HISTORY", rows):
            rtype = rtype.upper()
            product = Product.objects.filter(sku=code).first()
            batch = None if number in ("", "-") else Batch.objects.filter(batch_number=number).first()
            if rtype not in (StockMovement.SALE, StockMovement.DISPOSAL, StockMovement.RESTOCK):
                self._skip("HISTORY", line_no, f"unknown record type {rtype}")
                continue
            if product is None or (number not in ("", "-") and batch is None):
                self._skip("HISTORY", line_no, "unknown product or batch")
                continue
            if rtype != StockMovement.RESTOCK and batch is None:
                self._skip("HISTORY", line_no, f"{rtype} needs a batch number")
                continue
            try:
                qty = int(qty)
            except ValueError:
                self._skip("HISTORY", line_no, "invalid quantity")
                continue
            _, created = StockMovement.objects.get_or_create(
                movement_type=rtype, product=product, batch=batch, quantity=qty, notes=notes)
            self.stats["move_new" if created else "move_old"] += 1
            if created and rtype in (StockMovement.SALE, StockMovement.DISPOSAL):
                batch.quantity_remaining = max(0, batch.quantity_remaining - qty)
                batch.save(update_fields=["quantity_remaining"])