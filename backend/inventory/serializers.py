from rest_framework import serializers

from .models import Batch, Product, Sale, SaleItem, StockRequest, User


class ProductSerializer(serializers.ModelSerializer):
    """Product + derived stock info (what the POS needs)."""
    stock_quantity = serializers.IntegerField(read_only=True)
    sellable_quantity = serializers.IntegerField(read_only=True)
    expired_quantity = serializers.IntegerField(read_only=True)
    expiry_date = serializers.DateField(read_only=True)
    days_remaining = serializers.IntegerField(read_only=True)
    status = serializers.CharField(read_only=True)
    low_stock = serializers.BooleanField(read_only=True)
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id", "sku", "name", "category", "description", "image_url", "purchase_price", "price",
            "minimum_stock", "near_expiry_days", "stock_quantity", "sellable_quantity",
            "expired_quantity", "expiry_date", "days_remaining", "status", "low_stock",
        ]

    def get_image_url(self, obj):
        if obj.image:
            request = self.context.get("request")
            return request.build_absolute_uri(obj.image.url) if request else obj.image.url
        return None


class BatchSerializer(serializers.ModelSerializer):
    product_id = serializers.IntegerField(read_only=True)
    sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    category = serializers.CharField(source="product.category", read_only=True)
    price = serializers.DecimalField(source="product.price", max_digits=10, decimal_places=2, read_only=True)
    days_remaining = serializers.IntegerField(read_only=True)
    status = serializers.CharField(read_only=True)

    class Meta:
        model = Batch
        fields = [
            "id", "product_id", "sku", "product_name", "category", "price", "batch_number",
            "quantity_received", "quantity_remaining", "date_received", "expiration_date",
            "days_remaining", "status",
        ]
        read_only_fields = ["batch_number", "quantity_received", "date_received"]

    def update(self, instance, validated_data):
        instance = super().update(instance, validated_data)
        if instance.quantity_remaining > instance.quantity_received:
            instance.quantity_received = instance.quantity_remaining
            instance.save(update_fields=["quantity_received"])
        return instance


class ReceiveStockSerializer(serializers.Serializer):
    sku = serializers.CharField(max_length=40)
    name = serializers.CharField(max_length=150, required=False)
    category = serializers.CharField(max_length=80, required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)
    purchase_price = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, min_value=0)
    price = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, min_value=0)
    minimum_stock = serializers.IntegerField(required=False, min_value=0)
    batch_number = serializers.CharField(max_length=60, required=False, allow_blank=True)
    quantity_received = serializers.IntegerField(min_value=1)
    date_received = serializers.DateField(required=False)
    expiration_date = serializers.DateField()

    def validate(self, attrs):
        if not Product.objects.filter(sku=attrs["sku"]).exists():
            for field in ("name", "price"):
                if field not in attrs:
                    raise serializers.ValidationError({field: "Required for a new product code."})
        number = attrs.get("batch_number")
        if number and Batch.objects.filter(batch_number=number).exists():
            raise serializers.ValidationError({"batch_number": "This batch number already exists."})
        return attrs


class SaleItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = SaleItem
        fields = ["sku", "product_name", "quantity", "unit_price", "subtotal"]


class SaleSerializer(serializers.ModelSerializer):
    items = SaleItemSerializer(many=True, read_only=True)
    cashier_id = serializers.IntegerField(source="cashier.id", read_only=True)
    cashier_name = serializers.CharField(source="cashier.username", read_only=True)

    class Meta:
        model = Sale
        fields = ["id", "cashier_id", "cashier_name", "total", "created_at", "items"]


class StockRequestSerializer(serializers.ModelSerializer):
    sku = serializers.CharField(source="display_sku", read_only=True)
    product_name = serializers.CharField(source="display_name", read_only=True)
    is_new_product = serializers.SerializerMethodField()
    requested_by_name = serializers.CharField(source="requested_by.username", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.username", read_only=True, default="")

    class Meta:
        model = StockRequest
        fields = [
            "id", "sku", "product_name", "is_new_product", "requested_qty",
            "expected_expiry_date", "notes", "status", "requested_by_name",
            "reviewed_by_name", "created_at", "reviewed_at",
        ]

    def get_is_new_product(self, obj):
        return obj.product is None


class StaffUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=True, min_length=3)
    role_display = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "email", "role", "role_display", "is_active", "password", "date_joined"]
        read_only_fields = ["id", "date_joined"]

    def create(self, validated_data):
        password = validated_data.pop("password")
        role = validated_data.get("role", User.Role.CASHIER)
        user = User.objects.create_user(
            username=validated_data["username"],
            email=validated_data.get("email", ""),
            password=password,
            role=role,
            is_staff=True,
        )
        return user