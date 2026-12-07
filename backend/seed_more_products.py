from datetime import timedelta
from decimal import Decimal
import os
import django


def _make_product_img(filename, title, bg_rgb, media_root):
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    out_dir = os.path.join(media_root, "products")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, filename)
    img = Image.new("RGB", (260, 260), color=bg_rgb)
    draw = ImageDraw.Draw(img)
    draw.rectangle([12, 12, 248, 248], outline=(255, 255, 255), width=4)
    lines = title.split("\n")
    y = 105 - (len(lines) - 1) * 14
    for line in lines:
        draw.text((32, y), line, fill=(255, 255, 255))
        y += 28
    img.save(path, "PNG")
    return f"products/{filename}"


def run():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "grocery_project.settings")
    django.setup()

    from django.conf import settings
    from django.utils import timezone
    from inventory.models import Batch, Product

    today = timezone.localdate()

    items = [
        # --- MEAT (Fresh Cuts) ---
        ("PH-MEAT-001", "Chicken Leg Quarter 1kg", "Meat", Decimal("145.00"), Decimal("178.00"), 10, 18, today + timedelta(days=4), (27, 94, 32), "CHICKEN\nLEG 1KG"),
        ("PH-MEAT-002", "Beef Brisket 1kg", "Meat", Decimal("340.00"), Decimal("395.00"), 8, 14, today + timedelta(days=5), (183, 28, 28), "BEEF\nBRISKET 1KG"),
        ("PH-MEAT-003", "Pork Belly (Liempo) 1kg", "Meat", Decimal("245.00"), Decimal("289.00"), 10, 16, today + timedelta(days=3), (198, 40, 40), "PORK BELLY\nLIEMPO 1KG"),
        ("PH-MEAT-004", "Chicken Breast Fillet 1kg", "Meat", Decimal("165.00"), Decimal("198.00"), 10, 15, today + timedelta(days=6), (46, 125, 50), "CHICKEN\nBREAST 1KG"),
        ("PH-MEAT-005", "Pork Kasim (Shoulder) 1kg", "Meat", Decimal("210.00"), Decimal("249.00"), 8, 14, today + timedelta(days=4), (165, 39, 39), "PORK KASIM\nSHOULDER 1KG"),
        ("PH-MEAT-006", "Beef Chuck Cubes 1kg", "Meat", Decimal("315.00"), Decimal("368.00"), 6, 12, today + timedelta(days=2), (140, 24, 24), "BEEF CHUCK\nCUBES 1KG"),

        # --- CANS ---
        ("PH-CANNED-001", "Corned Beef 150g", "Cans", Decimal("40.00"), Decimal("49.00"), 15, 25, today + timedelta(days=6), (183, 28, 28), "CORNED\nBEEF 150G"),
        ("PH-CANNED-002", "Sardines in Tomato Sauce 155g", "Cans", Decimal("22.00"), Decimal("28.00"), 20, 35, today + timedelta(days=14), (198, 40, 40), "SARDINES\n155G"),
        ("PH-CANNED-003", "Meat Loaf 150g", "Cans", Decimal("30.00"), Decimal("37.00"), 12, 20, today + timedelta(days=18), (46, 125, 50), "MEAT LOAF\n150G"),
        ("PH-CANNED-004", "Century Tuna Flakes in Oil 180g", "Cans", Decimal("38.00"), Decimal("46.00"), 15, 24, today + timedelta(days=44), (21, 101, 192), "CENTURY\nTUNA 180G"),
        ("PH-CANNED-005", "555 Fried Sardines Spanish Style 155g", "Cans", Decimal("29.00"), Decimal("36.00"), 12, 22, today + timedelta(days=30), (165, 39, 39), "SPANISH\nSARDINES"),
        ("PH-CANNED-006", "Sweet Style Corned Beef 175g", "Cans", Decimal("45.00"), Decimal("55.00"), 10, 18, today + timedelta(days=25), (140, 24, 24), "SWEET\nCORNED BEEF"),
        ("PH-CANNED-007", "Whole Sweet Corn Kernel 425g", "Cans", Decimal("36.00"), Decimal("45.00"), 10, 20, today + timedelta(days=50), (219, 158, 0), "SWEET CORN\n425G"),
        ("PH-CANNED-008", "Mushroom Pieces & Stems 400g", "Cans", Decimal("42.00"), Decimal("52.00"), 8, 16, today + timedelta(days=40), (109, 76, 65), "MUSHROOM\n400G"),

        # --- JUICES & BEVERAGES ---
        ("PH-BEVERAGE-001", "Milo Chocolate Powder 300g", "Juices", Decimal("78.00"), Decimal("94.00"), 10, 16, today + timedelta(days=20), (27, 94, 32), "MILO\n300G PACK"),
        ("PH-BEVERAGE-002", "Kopiko Brown Coffee 10s", "Juices", Decimal("65.00"), Decimal("79.00"), 12, 22, today + timedelta(days=30), (78, 52, 46), "KOPIKO\nBROWN 10S"),
        ("PH-BEVERAGE-003", "Del Monte Pineapple Juice 1L", "Juices", Decimal("68.00"), Decimal("82.00"), 10, 14, today - timedelta(days=3), (230, 81, 0), "PINEAPPLE\nJUICE 1L"),
        ("PH-BEVERAGE-004", "C2 Green Tea Apple 500ml", "Juices", Decimal("24.00"), Decimal("30.00"), 20, 30, today + timedelta(days=12), (46, 125, 50), "C2 APPLE\n500ML"),
        ("PH-BEVERAGE-005", "Minute Maid Pulpy Orange 240ml", "Juices", Decimal("22.00"), Decimal("28.00"), 15, 25, today + timedelta(days=9), (239, 108, 0), "PULPY\nORANGE 240ML"),
        ("PH-BEVERAGE-006", "Zesto Mango Juice Drink 200ml", "Juices", Decimal("11.00"), Decimal("15.00"), 25, 40, today + timedelta(days=15), (245, 166, 35), "ZESTO\nMANGO 200ML"),
        ("PH-BEVERAGE-007", "Nescafe Classic Twin Pack 46g", "Juices", Decimal("28.00"), Decimal("35.00"), 15, 28, today + timedelta(days=60), (93, 64, 55), "NESCAFE\nCLASSIC 46G"),
        ("PH-BEVERAGE-008", "Gatorade Blue Bolt 500ml", "Juices", Decimal("32.00"), Decimal("40.00"), 12, 20, today + timedelta(days=35), (21, 101, 192), "GATORADE\nBLUE 500ML"),

        # --- RICE ---
        ("PH-RICE-001", "Dinorado Rice 5kg", "Rice", Decimal("245.00"), Decimal("285.00"), 8, 12, today + timedelta(days=90), (27, 94, 32), "DINORADO\nRICE 5KG"),
        ("PH-RICE-002", "Jasmine Rice 5kg", "Rice", Decimal("230.00"), Decimal("268.00"), 8, 15, today + timedelta(days=85), (46, 125, 50), "JASMINE\nRICE 5KG"),
        ("PH-RICE-003", "Sinandomeng Rice 5kg", "Rice", Decimal("215.00"), Decimal("250.00"), 10, 16, today + timedelta(days=80), (56, 142, 60), "SINANDOMENG\nRICE 5KG"),
        ("PH-RICE-004", "Brown Rice 2kg", "Rice", Decimal("118.00"), Decimal("142.00"), 6, 10, today + timedelta(days=65), (121, 85, 72), "BROWN\nRICE 2KG"),
        ("PH-RICE-005", "Glutinous Rice (Malagkit) 1kg", "Rice", Decimal("62.00"), Decimal("76.00"), 8, 14, today + timedelta(days=75), (85, 139, 47), "MALAGKIT\nRICE 1KG"),

        # --- DAIRY ---
        ("PH-DAIRY-001", "Alaska Evaporated Milk 370ml", "Dairy", Decimal("34.00"), Decimal("42.00"), 15, 24, today + timedelta(days=4), (27, 94, 32), "ALASKA\nEVAP 370ML"),
        ("PH-DAIRY-002", "Alaska Condensed Milk 390g", "Dairy", Decimal("40.00"), Decimal("49.00"), 15, 23, today + timedelta(days=10), (46, 125, 50), "ALASKA\nCONDENSED"),
        ("PH-DAIRY-003", "Eden Cheese 165g", "Dairy", Decimal("48.00"), Decimal("58.00"), 10, 18, today + timedelta(days=25), (56, 142, 60), "EDEN\nCHEESE 165G"),
        ("PH-DAIRY-004", "Bear Brand Sterilized Milk 200ml", "Dairy", Decimal("23.00"), Decimal("29.00"), 15, 25, today + timedelta(days=7), (30, 136, 229), "BEAR BRAND\nSTERILIZED"),
        ("PH-DAIRY-005", "Magnolia Cheezee Spread 235g", "Dairy", Decimal("65.00"), Decimal("78.00"), 8, 14, today + timedelta(days=22), (249, 168, 37), "MAGNOLIA\nCHEEZEE"),
        ("PH-DAIRY-006", "Anchor Unsalted Butter 227g", "Dairy", Decimal("115.00"), Decimal("138.00"), 6, 12, today + timedelta(days=18), (21, 101, 192), "ANCHOR\nBUTTER 227G"),

        # --- SNACKS ---
        ("PH-SNACK-001", "Piattos Cheese 85g", "Snacks", Decimal("28.00"), Decimal("35.00"), 15, 25, today + timedelta(days=28), (198, 40, 40), "PIATTOS\nCHEESE 85G"),
        ("PH-SNACK-002", "Nova Country Cheddar 78g", "Snacks", Decimal("26.00"), Decimal("33.00"), 15, 24, today + timedelta(days=26), (46, 125, 50), "NOVA\nCHEDDAR 78G"),
        ("PH-SNACK-003", "Boy Bawang Garlic 100g", "Snacks", Decimal("23.00"), Decimal("30.00"), 18, 30, today + timedelta(days=8), (27, 94, 32), "BOY BAWANG\nGARLIC 100G"),
        ("PH-SNACK-004", "Banana Chips 100g", "Snacks", Decimal("33.00"), Decimal("42.00"), 12, 20, today + timedelta(days=45), (230, 81, 0), "BANANA\nCHIPS 100G"),
        ("PH-SNACK-005", "SkyFlakes Crackers 250g", "Snacks", Decimal("34.00"), Decimal("42.00"), 12, 22, today + timedelta(days=50), (21, 101, 192), "SKYFLAKES\n250G PACK"),
        ("PH-SNACK-006", "Oishi Prawn Crackers Spicy 60g", "Snacks", Decimal("16.00"), Decimal("22.00"), 20, 32, today + timedelta(days=30), (211, 47, 47), "PRAWN\nCRACKERS"),

        # --- CONDIMENTS ---
        ("PH-COND-001", "Datu Puti Vinegar 385ml", "Condiments", Decimal("18.00"), Decimal("24.00"), 15, 26, today + timedelta(days=60), (27, 94, 32), "DATU PUTI\nVINEGAR"),
        ("PH-COND-002", "Silver Swan Soy Sauce 385ml", "Condiments", Decimal("20.00"), Decimal("26.00"), 15, 28, today + timedelta(days=55), (38, 50, 56), "SOY SAUCE\n385ML"),
        ("PH-COND-003", "Jufran Banana Ketchup 320g", "Condiments", Decimal("34.00"), Decimal("43.00"), 12, 20, today + timedelta(days=2), (198, 40, 40), "BANANA\nKETCHUP"),
        ("PH-COND-004", "UFC Tamis Anghang Chili Sauce 320g", "Condiments", Decimal("36.00"), Decimal("45.00"), 10, 18, today + timedelta(days=38), (183, 28, 28), "CHILI\nSAUCE 320G"),
        ("PH-COND-005", "Patis (Fish Sauce) 350ml", "Condiments", Decimal("22.00"), Decimal("29.00"), 12, 20, today + timedelta(days=48), (198, 124, 0), "PATIS\n350ML"),
    ]

    for sku, name, cat, cost, price, min_stk, qty, exp_date, rgb, label in items:
        img_rel = _make_product_img(f"{sku.lower().replace('-', '_')}.png", label, rgb, settings.MEDIA_ROOT)
        prod, created = Product.objects.update_or_create(
            sku=sku,
            defaults={
                "name": name,
                "category": cat,
                "purchase_price": cost,
                "price": price,
                "minimum_stock": min_stk,
                **({"image": img_rel} if img_rel else {}),
            },
        )
        Batch.objects.update_or_create(
            product=prod,
            batch_number=f"{sku}-B01",
            defaults={
                "quantity_received": qty,
                "quantity_remaining": qty,
                "date_received": today - timedelta(days=2),
                "expiration_date": exp_date,
            },
        )
        print(f"{'Added' if created else 'Updated'}: [{cat}] {sku} - {name}")


if __name__ == "__main__":
    run()