from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import authenticate
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status as http
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet, ReadOnlyModelViewSet

from .models import (EXPIRED, FRESH, NEAR_EXPIRY, STATUSES, Batch, Product, Sale,
                     SaleItem, StockMovement, StockRequest, User)
from .serializers import (BatchSerializer, ProductSerializer, ReceiveStockSerializer,
                          SaleSerializer, StaffUserSerializer, StockRequestSerializer)
from .validators import (flatten_field_errors, validate_admin_account_payload,
                         validate_strong_password_details)


class StockingOrAdminWrite(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        return request.method in SAFE_METHODS or user.is_superuser or user.role == User.Role.STOCKING


class IsAdminUserRole(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_superuser)


class IsCashier(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and (user.role == User.Role.CASHIER or user.is_superuser))


def _api_adjustment_movement_type():
    for attr in ("ADJUSTMENT", "STOCK_ADJUSTMENT", "IN", "OUT"):
        val = getattr(StockMovement, attr, None)
        if val:
            return val
    return StockMovement.DISPOSAL


def _compute_batch_expiry_meta(batch, today=None):
    today = today or timezone.localdate()
    exp_date = getattr(batch, "expiration_date", None)
    if exp_date is None:
        return {
            "remaining_days": None,
            "expiry_tier": "SAFE",
            "expiry_label": "Safe",
        }

    days_left = (exp_date - today).days
    if days_left < 0:
        return {"remaining_days": days_left, "expiry_tier": "EXPIRED", "expiry_label": "Expired"}
    if days_left <= 3:
        return {"remaining_days": days_left, "expiry_tier": "CRITICAL", "expiry_label": "Critical"}
    if days_left <= 7:
        return {"remaining_days": days_left, "expiry_tier": "EXPIRING_SOON", "expiry_label": "Expiring Soon"}
    if days_left <= 30:
        return {"remaining_days": days_left, "expiry_tier": "NEARING_EXPIRY", "expiry_label": "Nearing Expiration"}
    return {"remaining_days": days_left, "expiry_tier": "SAFE", "expiry_label": "Safe"}


class LoginView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        username = (request.data.get("username") or "").strip()
        password = request.data.get("password") or ""
        user = authenticate(request, username=username, password=password)
        if user is None or not user.is_active:
            return Response({"detail": "Invalid username or password."}, status=http.HTTP_400_BAD_REQUEST)
        token, _ = Token.objects.get_or_create(user=user)
        role = "admin" if user.is_superuser else user.role
        return Response({
            "token": token.key,
            "user": {"id": user.id, "username": user.username, "role": role, "is_superuser": user.is_superuser},
        })


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response({"detail": "Logged out."})


class ProductViewSet(ModelViewSet):
    queryset = Product.objects.prefetch_related("batches")
    serializer_class = ProductSerializer
    permission_classes = [StockingOrAdminWrite]

    def get_queryset(self):
        qs = super().get_queryset()
        search = (self.request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(sku__icontains=search) | Q(category__icontains=search))
        return qs

    def list(self, request, *args, **kwargs):
        products = list(self.filter_queryset(self.get_queryset()))
        params = request.query_params
        if params.get("available") in ("1", "true", "True"):
            products = [p for p in products if p.stock_quantity > 0]
        wanted = (params.get("status") or "").upper()
        if wanted in STATUSES:
            products = [p for p in products if p.status == wanted]
        return Response(self.get_serializer(products, many=True).data)

    @action(detail=True, methods=["post"], permission_classes=[StockingOrAdminWrite])
    def adjust(self, request, pk=None):
        product = self.get_object()
        direction = (request.data.get("direction") or "subtract").strip().lower()
        reason = (request.data.get("reason") or "Manual Adjustment").strip()
        notes = (request.data.get("notes") or "").strip()

        try:
            qty = int(request.data.get("qty", 0))
        except (TypeError, ValueError):
            qty = 0

        if qty <= 0:
            return Response({"detail": "Quantity must be greater than zero."}, status=http.HTTP_400_BAD_REQUEST)

        mv_type = _api_adjustment_movement_type()
        detail_note = f"[ADJ:{direction.upper()} - {reason}]" + (f" {notes}" if notes else "")

        with transaction.atomic():
            product_batches = list(
                Batch.objects.select_for_update()
                .filter(product=product)
                .order_by("expiration_date", "id")
            )

            if direction in ("subtract", "deduct", "remove", "minus"):
                available = sum(b.quantity_remaining for b in product_batches if b.quantity_remaining > 0)
                if qty > available:
                    return Response(
                        {"detail": f"Only {available} unit(s) available in batch stock (requested {qty})."},
                        status=http.HTTP_400_BAD_REQUEST,
                    )

                need = qty
                touched_batch = None
                for b in product_batches:
                    if need == 0 or b.quantity_remaining <= 0:
                        continue
                    take = min(b.quantity_remaining, need)
                    b.quantity_remaining -= take
                    b.save(update_fields=["quantity_remaining"])
                    touched_batch = b
                    need -= take

                StockMovement.objects.create(
                    movement_type=mv_type,
                    product=product,
                    batch=touched_batch,
                    quantity=qty,
                    notes=detail_note,
                    user=request.user,
                )
            else:
                target_batch = next((b for b in product_batches if b.quantity_remaining > 0), None)
                if target_batch is None:
                    batch_no = BatchViewSet._next_batch_number(product)
                    target_batch = Batch.objects.create(
                        product=product,
                        batch_number=batch_no,
                        quantity_received=qty,
                        quantity_remaining=qty,
                        expiration_date=timezone.localdate(),
                    )
                else:
                    target_batch.quantity_remaining += qty
                    target_batch.save(update_fields=["quantity_remaining"])

                StockMovement.objects.create(
                    movement_type=mv_type,
                    product=product,
                    batch=target_batch,
                    quantity=qty,
                    notes=detail_note,
                    user=request.user,
                )

        product.refresh_from_db()
        return Response({
            "detail": f"Adjusted {direction} {qty} unit(s) for {product.name}.",
            "product": ProductSerializer(product).data,
        })


class BatchViewSet(ModelViewSet):
    queryset = Batch.objects.select_related("product")
    serializer_class = BatchSerializer
    permission_classes = [StockingOrAdminWrite]

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        search = (params.get("search") or "").strip()
        if search:
            qs = qs.filter(Q(product__name__icontains=search) | Q(product__sku__icontains=search)
                           | Q(batch_number__icontains=search))
        if params.get("include_empty") not in ("1", "true", "True") and self.action == "list":
            qs = qs.filter(quantity_remaining__gt=0)
        return qs

    def list(self, request, *args, **kwargs):
        today = timezone.localdate()
        batches = list(self.filter_queryset(self.get_queryset()))
        params = request.query_params

        wanted_status = (params.get("status") or "").upper()
        if wanted_status in STATUSES:
            batches = [b for b in batches if b.status == wanted_status]

        exp_filter = (params.get("filter") or params.get("expiration_filter") or "all").strip().lower()
        if exp_filter == "today":
            batches = [b for b in batches if b.expiration_date == today]
        elif exp_filter == "next_7_days":
            end_7 = today + timedelta(days=7)
            batches = [b for b in batches if b.expiration_date and today <= b.expiration_date <= end_7]
        elif exp_filter == "this_month":
            batches = [
                b for b in batches
                if b.expiration_date and b.expiration_date.year == today.year and b.expiration_date.month == today.month
            ]
        elif exp_filter == "this_year":
            batches = [b for b in batches if b.expiration_date and b.expiration_date.year == today.year]
        elif exp_filter == "expired":
            batches = [b for b in batches if b.expiration_date and b.expiration_date < today]

        tier_filter = (params.get("expiry_tier") or "").strip().upper()
        meta_map = {b.id: _compute_batch_expiry_meta(b, today=today) for b in batches}
        if tier_filter in ("EXPIRED", "CRITICAL", "EXPIRING_SOON", "NEARING_EXPIRY", "SAFE"):
            batches = [b for b in batches if meta_map[b.id]["expiry_tier"] == tier_filter]

        sort_by = (params.get("sort") or "nearest_expiry").strip().lower()
        if sort_by == "latest_expiry":
            batches.sort(key=lambda b: (b.expiration_date is None, -(b.expiration_date.toordinal()) if b.expiration_date else 0, b.id))
        elif sort_by == "name":
            batches.sort(key=lambda b: ((b.product.name or "").lower(), b.expiration_date or today, b.id))
        elif sort_by == "remaining_stock":
            batches.sort(key=lambda b: (-(b.quantity_remaining or 0), b.expiration_date or today, b.id))
        elif sort_by == "status":
            tier_order = {"EXPIRED": 0, "CRITICAL": 1, "EXPIRING_SOON": 2, "NEARING_EXPIRY": 3, "SAFE": 4}
            batches.sort(key=lambda b: (tier_order.get(meta_map[b.id]["expiry_tier"], 9), b.expiration_date or today, b.id))
        else:
            batches.sort(key=lambda b: (b.expiration_date is None, b.expiration_date or today, b.id))

        serialized = self.get_serializer(batches, many=True).data
        for row, b in zip(serialized, batches):
            meta = meta_map[b.id]
            row["remaining_days"] = meta["remaining_days"]
            row["expiry_tier"] = meta["expiry_tier"]
            row["expiry_label"] = meta["expiry_label"]
            row["recorded_by"] = request.user.username if request.user.is_authenticated else ""

        return Response(serialized)

    def create(self, request, *args, **kwargs):
        ser = ReceiveStockSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        with transaction.atomic():
            product, _ = Product.objects.get_or_create(sku=d["sku"], defaults={
                "name": d.get("name", d["sku"]), "category": d.get("category", ""),
                "description": d.get("description", ""), "purchase_price": d.get("purchase_price", 0),
                "price": d.get("price", 0), "minimum_stock": d.get("minimum_stock", 0),
            })
            number = d.get("batch_number") or self._next_batch_number(product)
            batch = Batch.objects.create(
                product=product, batch_number=number, quantity_received=d["quantity_received"],
                quantity_remaining=d["quantity_received"],
                date_received=d.get("date_received") or timezone.localdate(),
                expiration_date=d["expiration_date"])
            StockMovement.objects.create(
                movement_type=StockMovement.RESTOCK, product=product, batch=batch,
                quantity=batch.quantity_received, notes="Stock received", user=request.user)
        return Response(BatchSerializer(batch).data, status=http.HTTP_201_CREATED)

    @staticmethod
    def _next_batch_number(product):
        n = product.batches.count() + 1
        while Batch.objects.filter(batch_number=f"{product.sku}-B{n:02d}").exists():
            n += 1
        return f"{product.sku}-B{n:02d}"

    @staticmethod
    def _dispose(batch, user, notes):
        qty = batch.quantity_remaining
        StockMovement.objects.create(movement_type=StockMovement.DISPOSAL, product=batch.product,
                                     batch=batch, quantity=qty, notes=notes, user=user)
        batch.quantity_remaining = 0
        batch.save(update_fields=["quantity_remaining"])
        return qty

    @action(detail=True, methods=["post"])
    def dispose(self, request, pk=None):
        batch = self.get_object()
        if batch.quantity_remaining == 0:
            return Response({"detail": "This batch has no remaining stock."}, status=http.HTTP_400_BAD_REQUEST)
        qty = self._dispose(batch, request.user, request.data.get("notes") or "Disposed")
        return Response({"disposed_units": qty})

    @action(detail=False, methods=["post"], url_path="dispose-expired")
    def dispose_expired(self, request):
        batches = [b for b in Batch.objects.select_related("product").filter(quantity_remaining__gt=0)
                   if b.status == EXPIRED]
        with transaction.atomic():
            units = sum(self._dispose(b, request.user, "Expired stock disposed (bulk)") for b in batches)
        return Response({"disposed_batches": len(batches), "disposed_units": units})

    @action(detail=False, methods=["get"], url_path="disposals")
    def disposals(self, request):
        movements = (
            StockMovement.objects.select_related("product", "batch", "user")
            .filter(movement_type=StockMovement.DISPOSAL)
            .order_by("-id")
        )
        data = [
            {
                "id": m.id,
                "sku": m.product.sku if m.product else "",
                "product_name": m.product.name if m.product else "",
                "batch_number": m.batch.batch_number if m.batch else "",
                "expiration_date": str(m.batch.expiration_date) if (m.batch and m.batch.expiration_date) else "",
                "quantity_disposed": m.quantity,
                "notes": m.notes or "Disposed",
                "disposed_by": m.user.username if m.user else "System",
                "created_at": m.created_at.isoformat() if hasattr(m, "created_at") and m.created_at else "",
            }
            for m in movements
        ]
        return Response(data)

    @action(detail=False, methods=["get"])
    def summary(self, request):
        counts = {FRESH: 0, NEAR_EXPIRY: 0, EXPIRED: 0}
        for b in Batch.objects.select_related("product").filter(quantity_remaining__gt=0):
            counts[b.status] += 1
        products = list(Product.objects.prefetch_related("batches"))
        return Response({
            "total": len(products),
            "fresh": counts[FRESH],
            "near_expiry": counts[NEAR_EXPIRY],
            "expired": counts[EXPIRED],
            "low_stock": sum(1 for p in products if p.low_stock),
            "pending_requests": StockRequest.objects.filter(status=StockRequest.PENDING).count(),
        })


class StockRequestViewSet(ReadOnlyModelViewSet):
    queryset = StockRequest.objects.select_related("product", "requested_by", "reviewed_by")
    serializer_class = StockRequestSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset()
        status_param = (self.request.query_params.get("status") or "").upper()
        if status_param in (StockRequest.PENDING, StockRequest.APPROVED, StockRequest.REJECTED):
            qs = qs.filter(status=status_param)
        return qs

    @action(detail=True, methods=["post"], permission_classes=[IsAdminUserRole])
    def approve(self, request, pk=None):
        stock_req = self.get_object()
        if stock_req.status != StockRequest.PENDING:
            return Response({"detail": "Request already processed."}, status=http.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            product = stock_req.product
            if product is None:
                product, _ = Product.objects.get_or_create(
                    sku=stock_req.new_sku,
                    defaults={
                        "name": stock_req.new_name,
                        "category": stock_req.new_category,
                        "price": stock_req.new_price or Decimal("0.00"),
                        "purchase_price": (stock_req.new_price or Decimal("0.00")) * Decimal("0.80"),
                        "image": stock_req.new_image,
                    },
                )
                stock_req.product = product

            number = BatchViewSet._next_batch_number(product)
            batch = Batch.objects.create(
                product=product,
                batch_number=number,
                quantity_received=stock_req.requested_qty,
                quantity_remaining=stock_req.requested_qty,
                expiration_date=stock_req.expected_expiry_date,
            )
            StockMovement.objects.create(
                movement_type=StockMovement.RESTOCK,
                product=product,
                batch=batch,
                quantity=stock_req.requested_qty,
                notes=f"Approved Stock Request #{stock_req.id} (Admin Desktop)",
                user=request.user,
            )
            stock_req.status = StockRequest.APPROVED
            stock_req.reviewed_by = request.user
            stock_req.reviewed_at = timezone.now()
            stock_req.save()

        return Response(StockRequestSerializer(stock_req).data)

    @action(detail=True, methods=["post"], permission_classes=[IsAdminUserRole])
    def reject(self, request, pk=None):
        stock_req = self.get_object()
        if stock_req.status != StockRequest.PENDING:
            return Response({"detail": "Request already processed."}, status=http.HTTP_400_BAD_REQUEST)
        stock_req.status = StockRequest.REJECTED
        stock_req.reviewed_by = request.user
        stock_req.reviewed_at = timezone.now()
        stock_req.save()
        return Response(StockRequestSerializer(stock_req).data)


class SaleViewSet(ReadOnlyModelViewSet):
    queryset = Sale.objects.select_related("cashier").prefetch_related("items")
    serializer_class = SaleSerializer
    permission_classes = [IsAuthenticated]


class UserManagementViewSet(ModelViewSet):
    queryset = User.objects.filter(is_superuser=False).order_by("-date_joined")
    serializer_class = StaffUserSerializer
    permission_classes = [IsAdminUserRole]

    def _validate_user_request(self, request, instance=None):
        username = (
            request.data.get("username")
            if "username" in request.data
            else getattr(instance, "username", "")
        ) or ""
        email = (
            request.data.get("email")
            if "email" in request.data
            else getattr(instance, "email", "")
        ) or ""
        password = request.data.get("password", "")
        confirm_password = request.data.get("confirm_password", None)

        errors = {}
        clean_username = username.strip()
        clean_email = email.strip().lower()

        if not clean_username:
            errors.setdefault("username", []).append("Username is required.")
        elif len(clean_username) < 4:
            errors.setdefault("username", []).append("Username must be at least 4 characters long.")
        else:
            qs = User.objects.filter(username__iexact=clean_username)
            if instance is not None:
                qs = qs.exclude(pk=instance.pk)
            if qs.exists():
                errors.setdefault("username", []).append("An account with this username already exists.")

        if clean_email:
            qs = User.objects.filter(email__iexact=clean_email)
            if instance is not None:
                qs = qs.exclude(pk=instance.pk)
            if qs.exists():
                errors.setdefault("email", []).append("An account with this email address already exists.")

        if instance is None or password:
            pwd_errors = validate_strong_password_details(
                password=password,
                confirm_password=confirm_password,
                username=clean_username,
                email=clean_email,
            )
            if pwd_errors:
                errors["password"] = pwd_errors

        if errors:
            raise DRFValidationError({
                "detail": "Account validation failed.",
                "errors": errors,
                "error_list": flatten_field_errors(errors),
            })

    def perform_create(self, serializer):
        self._validate_user_request(self.request, instance=None)
        role = (self.request.data.get("role") or "").strip().lower()
        is_admin = role == "admin"
        serializer.save(is_staff=is_admin, is_superuser=is_admin)

    def perform_update(self, serializer):
        self._validate_user_request(self.request, instance=serializer.instance)
        serializer.save()

    @action(detail=False, methods=["post"], url_path="create-admin")
    def create_admin(self, request):
        username = request.data.get("username", "")
        email = request.data.get("email", "")
        password = request.data.get("password", "")
        confirm_password = request.data.get("confirm_password", "")

        field_errors = validate_admin_account_payload(
            username=username,
            email=email,
            password=password,
            confirm_password=confirm_password,
        )
        if field_errors:
            return Response(
                {
                    "success": False,
                    "message": "Admin account creation failed. Please fix the validation errors.",
                    "errors": field_errors,
                    "error_list": flatten_field_errors(field_errors),
                },
                status=http.HTTP_400_BAD_REQUEST,
            )

        try:
            with transaction.atomic():
                create_kwargs = {
                    "username": username.strip(),
                    "email": email.strip().lower(),
                    "password": password,
                    "is_staff": True,
                    "is_superuser": True,
                }
                if hasattr(User, "Role") and hasattr(User.Role, "ADMIN"):
                    create_kwargs["role"] = User.Role.ADMIN
                admin_user = User.objects.create_user(**create_kwargs)
        except IntegrityError:
            return Response(
                {
                    "success": False,
                    "message": "An account with this username or email already exists.",
                    "errors": {"non_field_errors": ["An account with this username or email already exists."]},
                    "error_list": ["An account with this username or email already exists."],
                },
                status=http.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "success": True,
                "message": "Admin account created successfully!",
                "user": {
                    "id": admin_user.id,
                    "username": admin_user.username,
                    "email": admin_user.email,
                    "is_staff": admin_user.is_staff,
                    "is_superuser": admin_user.is_superuser,
                },
            },
            status=http.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path="toggle-active")
    def toggle_active(self, request, pk=None):
        staff = self.get_object()
        staff.is_active = not staff.is_active
        staff.save(update_fields=["is_active"])
        return Response({"id": staff.id, "username": staff.username, "is_active": staff.is_active})

    def destroy(self, request, *args, **kwargs):
        staff = self.get_object()
        with transaction.atomic():
            Sale.objects.filter(cashier=staff).update(cashier=request.user)
            StockMovement.objects.filter(user=staff).update(user=request.user)
            StockRequest.objects.filter(requested_by=staff).update(requested_by=request.user)
            StockRequest.objects.filter(reviewed_by=staff).update(reviewed_by=request.user)
            Token.objects.filter(user=staff).delete()
            staff.delete()
        return Response(status=http.HTTP_204_NO_CONTENT)


class CheckoutView(APIView):
    permission_classes = [IsCashier]

    def post(self, request):
        items = request.data.get("items")
        if not isinstance(items, list) or not items:
            return Response({"detail": "Cart is empty."}, status=http.HTTP_400_BAD_REQUEST)

        merged = {}
        for row in items:
            try:
                pid, qty = int(row["product_id"]), int(row["quantity"])
            except (KeyError, TypeError, ValueError):
                return Response({"detail": "Each item needs product_id and quantity."},
                                status=http.HTTP_400_BAD_REQUEST)
            if qty <= 0:
                return Response({"detail": "Quantities must be greater than zero."},
                                status=http.HTTP_400_BAD_REQUEST)
            merged[pid] = merged.get(pid, 0) + qty

        with transaction.atomic():
            products = {p.id: p for p in Product.objects.filter(id__in=merged)}
            by_product = defaultdict(list)
            locked = (Batch.objects.select_for_update().select_related("product")
                      .filter(product_id__in=merged, quantity_remaining__gt=0)
                      .order_by("expiration_date", "id"))
            for b in locked:
                by_product[b.product_id].append(b)

            errors, lines = [], []
            for pid, qty in merged.items():
                p = products.get(pid)
                if p is None:
                    errors.append(f"Product #{pid} no longer exists.")
                    continue
                live = by_product[pid]
                sellable = [b for b in live if b.status != EXPIRED]
                available = sum(b.quantity_remaining for b in sellable)
                if live and not sellable:
                    errors.append(f"{p.name} ({p.sku}) is EXPIRED and cannot be sold.")
                elif qty > available:
                    errors.append(f"{p.name} ({p.sku}): only {available} sellable in stock, requested {qty}.")
                else:
                    lines.append((p, qty, sellable))
            if errors:
                return Response({"detail": "Checkout rejected.", "errors": errors},
                                status=http.HTTP_400_BAD_REQUEST)

            sale = Sale.objects.create(cashier=request.user, total=Decimal("0"))
            total = Decimal("0")
            for p, qty, sellable in lines:
                subtotal = p.price * qty
                SaleItem.objects.create(sale=sale, product=p, sku=p.sku, product_name=p.name,
                                        quantity=qty, unit_price=p.price, subtotal=subtotal)
                total += subtotal
                need = qty
                for b in sellable:
                    if need == 0:
                        break
                    take = min(b.quantity_remaining, need)
                    b.quantity_remaining -= take
                    b.save(update_fields=["quantity_remaining"])
                    StockMovement.objects.create(
                        movement_type=StockMovement.SALE, product=p, batch=b, quantity=take,
                        notes=f"Sale #{sale.id}", sale=sale, user=request.user)
                    need -= take
            sale.total = total
            sale.save(update_fields=["total"])

        return Response(SaleSerializer(sale).data, status=http.HTTP_201_CREATED)