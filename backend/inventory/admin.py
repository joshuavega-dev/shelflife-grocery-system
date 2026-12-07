from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import Batch, Product, Sale, SaleItem, StockMovement, StockRequest, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (("Role", {"fields": ("role",)}),)
    list_display = ("username", "email", "role", "is_superuser", "is_active")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("sku", "name", "category", "price", "sellable_quantity", "status")
    search_fields = ("sku", "name", "category")


@admin.register(Batch)
class BatchAdmin(admin.ModelAdmin):
    list_display = ("batch_number", "product", "quantity_remaining", "expiration_date", "status")
    list_filter = ("expiration_date",)


@admin.register(StockRequest)
class StockRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "display_sku", "display_name", "requested_qty", "expected_expiry_date", "status", "requested_by")
    list_filter = ("status",)


admin.site.register(Sale)
admin.site.register(SaleItem)
admin.site.register(StockMovement)