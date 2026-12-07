from datetime import timedelta
from decimal import Decimal
import os
from django.apps import AppConfig
from django.conf import settings
from django.db.models.signals import post_migrate
from django.utils import timezone


def _generate_product_image(filename, label, bg_color):
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    media_dir = os.path.join(settings.MEDIA_ROOT, "products")
    os.makedirs(media_dir, exist_ok=True)
    filepath = os.path.join(media_dir, filename)
    if not os.path.exists(filepath):
        img = Image.new("RGB", (240, 240), color=bg_color)
        draw = ImageDraw.Draw(img)
        draw.rectangle([12, 12, 228, 228], outline=(255, 255, 255), width=4)
        lines = label.split("\n")
        y = 95 - (len(lines) - 1) * 14
        for line in lines:
            draw.text((28, y), line, fill=(255, 255, 255))
            y += 28
        img.save(filepath, "PNG")
    return f"products/{filename}"


def seed_initial_data(sender, **kwargs):
    from .models import Batch, Product

    if Product.objects.exists():
        return

    today = timezone.localdate()

    filipino_items = [
        # Meat (Fresh Cuts)
        ("PH-MEAT-001", "Chicken Leg Quarter 1kg", "Meat", Decimal("145.00"), Decimal("178.00"), 10, 18, today + timedelta(days=4), (27, 94, 32), "CHICKEN\nLEG 1KG"),
        ("PH-MEAT-002", "Beef Brisket 1kg", "Meat", Decimal("340.00"), Decimal("395.00"), 8, 14, today + timedelta(days=5), (183, 28, 28), "BEEF\nBRISKET"),
        ("PH-MEAT-003", "Pork Belly (Liempo) 1kg", "Meat", Decimal("245.00"), Decimal("289.00"), 10, 16, today + timedelta(days=3), (198, 40, 40), "PORK BELLY\nLIEMPO 1KG"),
        ("PH-MEAT-004", "Chicken Breast Fillet 1kg", "Meat", Decimal("165.00"), Decimal("198.00"), 10, 15, today + timedelta(days=6), (46, 125, 50), "CHICKEN\nBREAST 1KG"),

        # Cans
        ("PH-CANNED-001", "Corned Beef 150g", "Cans", Decimal("40.00"), Decimal("49.00"), 15, 25, today + timedelta(days=6), (183, 28, 28), "CORNED\nBEEF 150G"),
        ("PH-CANNED-002", "Sardines in Tomato Sauce 155g", "Cans", Decimal("22.00"), Decimal("28.00"), 20, 35, today + timedelta(days=14), (198, 40, 40), "SARDINES\n155G"),
        ("PH-CANNED-003", "Meat Loaf 150g", "Cans", Decimal("30.00"), Decimal("37.00"), 12, 20, today + timedelta(days=18), (46, 125, 50), "MEAT LOAF\n150G"),
        ("PH-CANNED-004", "Century Tuna Flakes 180g", "Cans", Decimal("38.00"), Decimal("46.00"), 15, 24, today + timedelta(days=44), (21, 101, 192), "CENTURY\nTUNA 180G"),

        # Juices & Beverages
        ("PH-BEVERAGE-001", "Milo Chocolate Powder 300g", "Juices", Decimal("78.00"), Decimal("94.00"), 10, 16, today + timedelta(days=20), (27, 94, 32), "MILO\n300G PACK"),
        ("PH-BEVERAGE-002", "Kopiko Brown Coffee 10s", "Juices", Decimal("65.00"), Decimal("79.00"), 12, 22, today + timedelta(days=30), (78, 52, 46), "KOPIKO\nBROWN 10S"),
        ("PH-BEVERAGE-003", "Del Monte Pineapple Juice 1L", "Juices", Decimal("68.00"), Decimal("82.00"), 10, 14, today - timedelta(days=3), (230, 81, 0), "DEL MONTE\nPINEAPPLE 1L"),
        ("PH-BEVERAGE-004", "C2 Green Tea Apple 500ml", "Juices", Decimal("24.00"), Decimal("30.00"), 20, 30, today + timedelta(days=12), (46, 125, 50), "C2 APPLE\n500ML"),

        # Rice
        ("PH-RICE-001", "Dinorado Rice 5kg", "Rice", Decimal("245.00"), Decimal("285.00"), 8, 12, today + timedelta(days=90), (27, 94, 32), "DINORADO\nRICE 5KG"),
        ("PH-RICE-002", "Jasmine Rice 5kg", "Rice", Decimal("230.00"), Decimal("268.00"), 8, 15, today + timedelta(days=85), (46, 125, 50), "JASMINE\nRICE 5KG"),

        # Dairy
        ("PH-DAIRY-001", "Alaska Evaporated Milk 370ml", "Dairy", Decimal("34.00"), Decimal("42.00"), 15, 24, today + timedelta(days=4), (27, 94, 32), "ALASKA\nEVAP 370ML"),
        ("PH-DAIRY-002", "Alaska Condensed Milk 390g", "Dairy", Decimal("40.00"), Decimal("49.00"), 15, 23, today + timedelta(days=10), (46, 125, 50), "ALASKA\nCONDENSED"),
        ("PH-DAIRY-003", "Eden Cheese 165g", "Dairy", Decimal("48.00"), Decimal("58.00"), 10, 18, today + timedelta(days=25), (56, 142, 60), "EDEN\nCHEESE 165G"),

        # Snacks
        ("PH-SNACK-003", "Boy Bawang Garlic 100g", "Snacks", Decimal("23.00"), Decimal("30.00"), 18, 30, today + timedelta(days=8), (46, 125, 50), "BOY BAWANG\nGARLIC 100G"),
        ("PH-LOCAL-004", "Banana Chips 100g", "Snacks", Decimal("33.00"), Decimal("42.00"), 12, 20, today + timedelta(days=45), (27, 94, 32), "BANANA\nCHIPS 100G"),

        # Condiments
        ("PH-COND-001", "Datu Puti Vinegar 385ml", "Condiments", Decimal("18.00"), Decimal("24.00"), 15, 26, today + timedelta(days=60), (27, 94, 32), "DATU PUTI\nVINEGAR"),
        ("PH-COND-002", "Soy Sauce 385ml", "Condiments", Decimal("20.00"), Decimal("26.00"), 15, 28, today + timedelta(days=55), (38, 50, 56), "SOY SAUCE\n385ML"),
        ("PH-COND-003", "Banana Ketchup 320g", "Condiments", Decimal("34.00"), Decimal("43.00"), 12, 20, today + timedelta(days=2), (198, 40, 40), "BANANA\nKETCHUP"),
    ]

    for sku, name, cat, cost, price, min_stk, qty, exp_date, rgb, badge in filipino_items:
        img_rel = _generate_product_image(f"{sku.lower().replace('-', '_')}.png", badge, rgb)
        prod = Product.objects.create(
            sku=sku,
            name=name,
            category=cat,
            purchase_price=cost,
            price=price,
            minimum_stock=min_stk,
            image=img_rel,
        )
        Batch.objects.create(
            product=prod,
            batch_number=f"{sku}-B01",
            quantity_received=qty,
            quantity_remaining=qty,
            date_received=today - timedelta(days=5),
            expiration_date=exp_date,
        )


class InventoryConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "inventory"

    def ready(self):
        post_migrate.connect(seed_initial_data, sender=self)