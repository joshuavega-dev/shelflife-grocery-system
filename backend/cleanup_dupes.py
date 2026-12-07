import os
import django


def run():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "grocery_project.settings")
    django.setup()

    from django.conf import settings
    from inventory.models import Product

    # Old/duplicate SKUs replaced by newer standardized SKUs
    old_skus = [
        "PH-LOCAL-004",  # replaced by PH-SNACK-004 (Banana Chips 100g)
    ]

    deleted_count, _ = Product.objects.filter(sku__in=old_skus).delete()
    print(f"Deleted duplicate products: {deleted_count}")

    # Optional: remove unused PNG files in media/products/
    products_dir = os.path.join(settings.MEDIA_ROOT, "products")
    if os.path.isdir(products_dir):
        referenced = set(
            Product.objects.exclude(image="").values_list("image", flat=True)
        )
        removed_files = 0
        for fname in os.listdir(products_dir):
            rel = f"products/{fname}"
            if fname.lower().endswith(".png") and rel not in referenced:
                os.remove(os.path.join(products_dir, fname))
                removed_files += 1
        print(f"Removed unused image files: {removed_files}")


if __name__ == "__main__":
    run()