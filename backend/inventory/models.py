from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

FRESH = "FRESH"
NEAR_EXPIRY = "NEAR_EXPIRY"
EXPIRED = "EXPIRED"
NO_STOCK = "NO_STOCK"
STATUSES = (FRESH, NEAR_EXPIRY, EXPIRED)


class User(AbstractUser):
    class Role(models.TextChoices):
        STOCKING = "stocking", "Stocking Specialist"
        CASHIER = "cashier", "Cashier"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CASHIER)

    def __str__(self):
        return f"{self.username} ({self.role})"


class Product(models.Model):
    """Catalog entry. Stock and expiry live on its Batches."""
    sku = models.CharField("product code", max_length=40, unique=True)
    name = models.CharField(max_length=150)
    category = models.CharField(max_length=80, blank=True)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="products/", null=True, blank=True)
    purchase_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    price = models.DecimalField("selling price", max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    minimum_stock = models.PositiveIntegerField(default=0)
    near_expiry_days = models.PositiveIntegerField(default=getattr(settings, "DEFAULT_NEAR_EXPIRY_DAYS", 7))

    class Meta:
        ordering = ["name"]

    def _live(self):
        return [b for b in self.batches.all() if b.quantity_remaining > 0]

    @property
    def sellable_batches(self):
        return sorted((b for b in self._live() if b.status != EXPIRED), key=lambda b: (b.expiration_date, b.id))

    @property
    def stock_quantity(self):
        return sum(b.quantity_remaining for b in self._live())

    @property
    def sellable_quantity(self):
        return sum(b.quantity_remaining for b in self.sellable_batches)

    @property
    def expired_quantity(self):
        return self.stock_quantity - self.sellable_quantity

    @property
    def featured_batch(self):
        sellable = self.sellable_batches
        if sellable:
            return sellable[0]
        expired = sorted(self._live(), key=lambda b: (b.expiration_date, b.id))
        return expired[0] if expired else None

    @property
    def status(self):
        b = self.featured_batch
        return b.status if b else NO_STOCK

    @property
    def expiry_date(self):
        b = self.featured_batch
        return b.expiration_date if b else None

    @property
    def days_remaining(self):
        b = self.featured_batch
        return b.days_remaining if b else None

    @property
    def low_stock(self):
        return self.sellable_quantity < self.minimum_stock

    def __str__(self):
        return f"{self.sku} - {self.name}"


class Batch(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="batches")
    batch_number = models.CharField(max_length=60, unique=True)
    quantity_received = models.PositiveIntegerField()
    quantity_remaining = models.PositiveIntegerField()
    date_received = models.DateField(default=timezone.localdate)
    expiration_date = models.DateField()

    class Meta:
        ordering = ["expiration_date", "id"]
        verbose_name_plural = "batches"

    @property
    def days_remaining(self):
        return (self.expiration_date - timezone.localdate()).days

    @property
    def status(self):
        days = self.days_remaining
        if days < 0:
            return EXPIRED
        if days <= self.product.near_expiry_days:
            return NEAR_EXPIRY
        return FRESH

    def __str__(self):
        return self.batch_number


class StockRequest(models.Model):
    """Submitted by Stocking Specialist, approved/rejected by Admin."""
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    STATUS_CHOICES = [(PENDING, "Pending"), (APPROVED, "Approved"), (REJECTED, "Rejected")]

    product = models.ForeignKey(Product, on_delete=models.CASCADE, null=True, blank=True, related_name="stock_requests")
    # Fields below are used if requesting a brand-new product SKU
    new_sku = models.CharField(max_length=40, blank=True)
    new_name = models.CharField(max_length=150, blank=True)
    new_category = models.CharField(max_length=80, blank=True)
    new_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    new_image = models.ImageField(upload_to="products/", null=True, blank=True)

    requested_qty = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    expected_expiry_date = models.DateField()
    notes = models.CharField(max_length=255, blank=True)

    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default=PENDING)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="submitted_requests")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_requests")
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    @property
    def display_sku(self):
        return self.product.sku if self.product else self.new_sku

    @property
    def display_name(self):
        return self.product.name if self.product else self.new_name

    def __str__(self):
        return f"Req #{self.id}: {self.display_name} (+{self.requested_qty}) [{self.status}]"


class Sale(models.Model):
    cashier = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="sales")
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Sale #{self.pk} - {self.total}"


class SaleItem(models.Model):
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True)
    sku = models.CharField(max_length=40)
    product_name = models.CharField(max_length=150)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)

    def __str__(self):
        return f"{self.quantity} x {self.product_name}"


class StockMovement(models.Model):
    SALE, DISPOSAL, RESTOCK = "SALE", "DISPOSAL", "RESTOCK"
    TYPES = [(SALE, "Sale"), (DISPOSAL, "Disposal"), (RESTOCK, "Restock")]

    movement_type = models.CharField(max_length=10, choices=TYPES)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="movements")
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name="movements")
    quantity = models.PositiveIntegerField()
    notes = models.CharField(max_length=255, blank=True)
    sale = models.ForeignKey(Sale, on_delete=models.SET_NULL, null=True, blank=True, related_name="movements")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.movement_type} {self.quantity} x {self.product.sku}"