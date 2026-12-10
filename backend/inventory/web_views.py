from collections import defaultdict
import csv
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from rest_framework import status as http
from rest_framework.authentication import SessionAuthentication
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    EXPIRED,
    NEAR_EXPIRY,
    Batch,
    Product,
    Sale,
    SaleItem,
    StockMovement,
    StockRequest,
    User,
)
from .serializers import SaleSerializer
from .validators import flatten_field_errors, validate_admin_account_payload
from .views import BatchViewSet, IsCashier


def _adjustment_movement_type():
    for attr in ("ADJUSTMENT", "STOCK_ADJUSTMENT", "IN", "OUT"):
        val = getattr(StockMovement, attr, None)
        if val:
            return val
    return StockMovement.DISPOSAL


def _is_admin_user(user):
    if not user or not user.is_authenticated:
        return False
    admin_role = getattr(User.Role, "ADMIN", "admin")
    return bool(user.is_superuser or getattr(user, "role", "") in (admin_role, "admin"))


def portal_login(request):
    if request.user.is_authenticated:
        if _is_admin_user(request.user):
            return redirect("admin_requests")
        if request.user.role == User.Role.CASHIER:
            return redirect("cashier_pos")
        return redirect("stocking_dashboard")

    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        user = authenticate(request, username=username, password=password)
        if user is None or not user.is_active:
            messages.error(request, "Invalid username or password.")
            return render(request, "portal/login.html")

        login(request, user)
        if _is_admin_user(user):
            return redirect("admin_requests")
        if user.role == User.Role.CASHIER:
            return redirect("cashier_pos")
        return redirect("stocking_dashboard")

    return render(request, "portal/login.html")


def portal_logout(request):
    logout(request)
    return redirect("portal_login")


@login_required
def admin_create_account_view(request):
    if not _is_admin_user(request.user):
        messages.error(request, "Admin access is required to create an admin account.")
        if request.user.role == User.Role.CASHIER:
            return redirect("cashier_pos")
        return redirect("stocking_dashboard")

    context = {
        "form_data": {"username": "", "email": ""},
        "field_errors": {},
        "error_messages": [],
    }

    if request.method == "POST":
        username = request.POST.get("username", "")
        email = request.POST.get("email", "")
        password = request.POST.get("password", "")
        confirm_password = request.POST.get("confirm_password", "")

        context["form_data"] = {
            "username": username.strip(),
            "email": email.strip(),
        }

        field_errors = validate_admin_account_payload(
            username=username,
            email=email,
            password=password,
            confirm_password=confirm_password,
        )

        if field_errors:
            context["field_errors"] = field_errors
            context["error_messages"] = flatten_field_errors(field_errors)
            messages.error(request, "Please fix the validation errors below before creating the admin account.")
            return render(request, "portal/create_admin.html", context)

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
                User.objects.create_user(**create_kwargs)
        except IntegrityError:
            context["error_messages"] = ["An account with this username or email already exists."]
            messages.error(request, "An account with this username or email already exists.")
            return render(request, "portal/create_admin.html", context)

        messages.success(request, "Admin account created successfully!")
        context["form_data"] = {"username": "", "email": ""}
        return render(request, "portal/create_admin.html", context)

    return render(request, "portal/create_admin.html", context)


@login_required
def stocking_dashboard(request):
    if request.user.role == User.Role.CASHIER and not _is_admin_user(request.user):
        messages.warning(request, "Cashier accounts use the POS Register.")
        return redirect("cashier_pos")

    all_products = list(Product.objects.prefetch_related("batches").order_by("name", "sku"))
    batches = sorted(
        list(Batch.objects.select_related("product").filter(quantity_remaining__gt=0)),
        key=lambda b: (
            0 if b.status == EXPIRED else (1 if b.status == NEAR_EXPIRY else 2),
            b.expiration_date,
            b.id,
        ),
    )
    my_requests = list(
        StockRequest.objects.select_related("product", "reviewed_by")
        .order_by("-created_at", "-id")[:50]
    )

    adj_type = _adjustment_movement_type()
    recent_adjustments = list(
        StockMovement.objects.select_related("product", "batch", "user")
        .filter(movement_type=adj_type)
        .order_by("-created_at", "-id")[:50]
    )

    disposal_movements = list(
        StockMovement.objects.select_related("product", "batch", "user")
        .filter(movement_type=StockMovement.DISPOSAL)
        .order_by("-created_at", "-id")
    )

    disposal_rows = []
    total_disposed_units = 0
    total_wastage_value = Decimal("0.00")
    for mv in disposal_movements:
        unit_cost = (
            mv.product.price
            if (mv.product and mv.product.price is not None)
            else Decimal("0.00")
        )
        loss_amount = (unit_cost * Decimal(mv.quantity or 0)).quantize(Decimal("0.01"))
        total_disposed_units += int(mv.quantity or 0)
        total_wastage_value += loss_amount
        disposal_rows.append({
            "movement": mv,
            "loss_amount": f"{loss_amount:.2f}",
        })

    if request.method == "POST":
        mode = (request.POST.get("mode") or "existing").strip().lower()
        notes = (request.POST.get("notes") or "").strip()
        exp_raw = (request.POST.get("expected_expiry_date") or "").strip()

        try:
            qty = int(request.POST.get("requested_qty") or 0)
        except (TypeError, ValueError):
            qty = 0

        if qty <= 0 or not exp_raw:
            messages.error(request, "Please enter a valid quantity and expiration date.")
            return redirect("stocking_dashboard")

        try:
            exp_date = timezone.datetime.strptime(exp_raw, "%Y-%m-%d").date()
        except ValueError:
            messages.error(request, "Invalid expiration date format.")
            return redirect("stocking_dashboard")

        if mode == "new":
            new_sku = (request.POST.get("new_sku") or "").strip()
            new_name = (request.POST.get("new_name") or "").strip()
            new_category = (request.POST.get("new_category") or "General").strip()
            price_raw = (request.POST.get("new_price") or "").strip()
            new_image = request.FILES.get("new_image")

            if not new_sku or not new_name:
                messages.error(request, "New Product SKU and Name are required.")
                return redirect("stocking_dashboard")

            try:
                new_price = Decimal(price_raw) if price_raw else Decimal("0.00")
            except InvalidOperation:
                messages.error(request, "Invalid selling price.")
                return redirect("stocking_dashboard")

            existing_prod = Product.objects.filter(sku__iexact=new_sku).first()
            StockRequest.objects.create(
                product=existing_prod,
                new_sku=new_sku,
                new_name=new_name,
                new_category=new_category,
                new_price=new_price,
                new_image=new_image,
                requested_qty=qty,
                expected_expiry_date=exp_date,
                notes=notes,
                requested_by=request.user,
            )
            messages.success(request, f"New product restock request for {new_name} submitted to Admin.")
            return redirect("stocking_dashboard")

        product_id_raw = (request.POST.get("product_id") or "").strip()
        product = Product.objects.filter(id=product_id_raw).first() if product_id_raw else None
        if product is None:
            messages.error(request, "Please select a valid existing product to restock.")
            return redirect("stocking_dashboard")

        StockRequest.objects.create(
            product=product,
            requested_qty=qty,
            expected_expiry_date=exp_date,
            notes=notes,
            requested_by=request.user,
        )
        messages.success(request, f"Restock request (+{qty}) for {product.name} sent to Admin.")
        return redirect("stocking_dashboard")

    context = {
        "all_products": all_products,
        "batches": batches,
        "my_requests": my_requests,
        "recent_adjustments": recent_adjustments,
        "disposal_rows": disposal_rows,
        "total_disposed_units": total_disposed_units,
        "total_wastage_value": f"{total_wastage_value:.2f}",
    }
    return render(request, "portal/stocking_dashboard.html", context)


@login_required
def adjust_stock_web(request):
    if request.user.role == User.Role.CASHIER and not _is_admin_user(request.user):
        messages.warning(request, "Access restricted.")
        return redirect("cashier_pos")

    if request.method != "POST":
        return redirect("stocking_dashboard")

    product = get_object_or_404(Product, id=request.POST.get("product_id"))
    direction = (request.POST.get("direction") or "subtract").strip().lower()
    reason = (request.POST.get("reason") or "Manual Adjustment").strip()
    notes = (request.POST.get("notes") or "").strip()
    exp_raw = (request.POST.get("adj_expiry_date") or "").strip()

    try:
        qty = int(request.POST.get("qty") or 0)
    except (TypeError, ValueError):
        qty = 0

    if qty <= 0:
        messages.error(request, "Adjustment quantity must be at least 1.")
        return redirect("stocking_dashboard")

    mv_type = _adjustment_movement_type()
    detail_note = f"[{direction.upper()} - {reason}]" + (f" {notes}" if notes else "")

    with transaction.atomic():
        product_batches = list(
            Batch.objects.select_for_update()
            .filter(product=product)
            .order_by("expiration_date", "id")
        )

        if direction == "subtract":
            available = sum(b.quantity_remaining for b in product_batches if b.quantity_remaining > 0)
            if qty > available:
                messages.error(
                    request,
                    f"Cannot deduct {qty} unit(s) of {product.name}; only {available} available in batches.",
                )
                return redirect("stocking_dashboard")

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
            messages.success(request, f"Deducted {qty} unit(s) from {product.name} ({reason}).")
        else:
            exp_date = None
            if exp_raw:
                try:
                    exp_date = timezone.datetime.strptime(exp_raw, "%Y-%m-%d").date()
                except ValueError:
                    messages.error(request, "Invalid batch expiry date format.")
                    return redirect("stocking_dashboard")

            target_batch = next((b for b in product_batches if b.quantity_remaining > 0), None)
            if target_batch is None or exp_date is not None:
                batch_no = BatchViewSet._next_batch_number(product)
                target_batch = Batch.objects.create(
                    product=product,
                    batch_number=batch_no,
                    quantity_received=qty,
                    quantity_remaining=qty,
                    expiration_date=exp_date or timezone.localdate(),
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
            messages.success(request, f"Added {qty} unit(s) to {product.name} ({reason}).")

    return redirect("stocking_dashboard")


@login_required
def dispose_single_batch_web(request, batch_id):
    if request.user.role == User.Role.CASHIER and not _is_admin_user(request.user):
        messages.warning(request, "Access restricted.")
        return redirect("cashier_pos")

    if request.method == "POST":
        batch = get_object_or_404(Batch.objects.select_related("product"), id=batch_id)
        if batch.quantity_remaining > 0:
            unit_cost = batch.product.price if batch.product and batch.product.price is not None else Decimal("0.00")
            loss_val = (unit_cost * Decimal(batch.quantity_remaining)).quantize(Decimal("0.01"))
            qty = BatchViewSet._dispose(batch, request.user, f"Disposed expired batch {batch.batch_number}")
            messages.success(
                request,
                f"Disposed batch {batch.batch_number} ({qty} units of {batch.product.name}) — Wastage Loss: ₱{loss_val:.2f}.",
            )
        else:
            messages.info(request, f"Batch {batch.batch_number} already has 0 remaining stock.")

    return redirect("stocking_dashboard")


@login_required
def dispose_expired_web(request):
    if request.user.role == User.Role.CASHIER and not _is_admin_user(request.user):
        messages.warning(request, "Access restricted.")
        return redirect("cashier_pos")

    if request.method == "POST":
        expired_batches = [
            b for b in Batch.objects.select_related("product").filter(quantity_remaining__gt=0)
            if b.status == EXPIRED
        ]
        total_units = 0
        total_loss = Decimal("0.00")
        with transaction.atomic():
            for b in expired_batches:
                unit_cost = b.product.price if b.product and b.product.price is not None else Decimal("0.00")
                total_loss += unit_cost * Decimal(b.quantity_remaining)
                total_units += BatchViewSet._dispose(b, request.user, "Expired stock disposed (bulk)")

        messages.success(
            request,
            f"Disposed {len(expired_batches)} expired batch(es) ({total_units} units) — Wastage Loss: ₱{total_loss:.2f}.",
        )

    return redirect("stocking_dashboard")


@login_required
def download_disposal_report_web(request):
    if request.user.role == User.Role.CASHIER and not _is_admin_user(request.user):
        return redirect("cashier_pos")

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="shelflife_wastage_log.csv"'

    writer = csv.writer(response)
    writer.writerow(["Date & Time", "SKU", "Product Name", "Batch #", "Expiration Date", "Disposed By", "Qty", "Wastage Loss (PHP)", "Notes"])

    movements = (
        StockMovement.objects.select_related("product", "batch", "user")
        .filter(movement_type=StockMovement.DISPOSAL)
        .order_by("-created_at", "-id")
    )
    total_qty = 0
    total_loss = Decimal("0.00")
    for mv in movements:
        unit_cost = mv.product.price if mv.product and mv.product.price is not None else Decimal("0.00")
        loss = (unit_cost * Decimal(mv.quantity or 0)).quantize(Decimal("0.01"))
        total_qty += int(mv.quantity or 0)
        total_loss += loss
        writer.writerow([
            timezone.localtime(mv.created_at).strftime("%Y-%m-%d %H:%M"),
            mv.product.sku if mv.product else "",
            mv.product.name if mv.product else "",
            mv.batch.batch_number if mv.batch else "",
            mv.batch.expiration_date.strftime("%Y-%m-%d") if (mv.batch and mv.batch.expiration_date) else "",
            mv.user.username if mv.user else "System",
            mv.quantity,
            f"{loss:.2f}",
            mv.notes or "",
        ])

    writer.writerow([])
    writer.writerow(["TOTAL", "", "", "", "", "", total_qty, f"{total_loss:.2f}", ""])
    return response


@login_required
def cashier_pos(request):
    if request.user.role == User.Role.STOCKING and not _is_admin_user(request.user):
        messages.warning(request, "Stocking accounts use the Stocker Workstation.")
        return redirect("stocking_dashboard")

    raw_products = list(Product.objects.prefetch_related("batches").order_by("name", "sku"))
    pos_entries = []

    for p in raw_products:
        sellable_batches = sorted(
            [
                b
                for b in p.batches.all()
                if (b.quantity_remaining or 0) > 0 and b.status != EXPIRED
            ],
            key=lambda b: (b.expiration_date is None, b.expiration_date, b.id),
        )

        near_batches = [b for b in sellable_batches if b.status == NEAR_EXPIRY]
        fresh_batches = [b for b in sellable_batches if b.status != NEAR_EXPIRY]

        base_price = Decimal(p.price or 0).quantize(Decimal("0.01"))
        discounted_price = (base_price * Decimal("0.95")).quantize(Decimal("0.01"))

        if near_batches:
            near_qty = sum(int(b.quantity_remaining or 0) for b in near_batches)
            earliest_near = next((b.expiration_date for b in near_batches if b.expiration_date), None)
            pos_entries.append({
                "key": f"{p.id}-near_expiry",
                "id": p.id,
                "tier": "near_expiry",
                "name": p.name,
                "sku": p.sku,
                "category": p.category or "General",
                "regular_price": f"{base_price:.2f}",
                "effective_price": f"{discounted_price:.2f}",
                "has_near_expiry_discount": True,
                "discount_percent": 5,
                "sellable_quantity": near_qty,
                "status": NEAR_EXPIRY,
                "expiry_date": earliest_near,
                "image_url": p.image.url if p.image else "",
            })

        if fresh_batches:
            fresh_qty = sum(int(b.quantity_remaining or 0) for b in fresh_batches)
            earliest_fresh = next((b.expiration_date for b in fresh_batches if b.expiration_date), None)
            pos_entries.append({
                "key": f"{p.id}-fresh",
                "id": p.id,
                "tier": "fresh",
                "name": p.name,
                "sku": p.sku,
                "category": p.category or "General",
                "regular_price": f"{base_price:.2f}",
                "effective_price": f"{base_price:.2f}",
                "has_near_expiry_discount": False,
                "discount_percent": 0,
                "sellable_quantity": fresh_qty,
                "status": fresh_batches[0].status,
                "expiry_date": earliest_fresh,
                "image_url": p.image.url if p.image else "",
            })

    recent_sales = list(
        Sale.objects.select_related("cashier")
        .prefetch_related("items")
        .order_by("-created_at", "-id")[:100]
    )
    store_total_sales = sum(
        (Decimal(s.total or 0) for s in Sale.objects.all()),
        Decimal("0.00"),
    ).quantize(Decimal("0.01"))

    return render(request, "portal/cashier_pos.html", {
        "pos_entries": pos_entries,
        "recent_sales": recent_sales,
        "store_total_sales": f"{store_total_sales:.2f}",
    })


@login_required
def download_sales_report_web(request):
    if request.user.role == User.Role.STOCKING and not _is_admin_user(request.user):
        return redirect("stocking_dashboard")

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="shelflife_sales_report.csv"'

    writer = csv.writer(response)
    writer.writerow(["Receipt #", "Date & Time", "Cashier", "Items Sold", "Total (PHP)"])

    sales = Sale.objects.select_related("cashier").prefetch_related("items").order_by("-created_at", "-id")
    grand_total = Decimal("0.00")
    for s in sales:
        items_str = "; ".join(f"{i.product_name} x{i.quantity} (₱{i.subtotal})" for i in s.items.all())
        amt = Decimal(s.total or 0)
        grand_total += amt
        writer.writerow([
            f"#{s.id:06d}",
            timezone.localtime(s.created_at).strftime("%Y-%m-%d %H:%M"),
            s.cashier.username if s.cashier else "Cashier",
            items_str,
            f"{amt:.2f}",
        ])

    writer.writerow([])
    writer.writerow(["STORE TOTAL SALES", "", "", "", f"{grand_total:.2f}"])
    return response


@login_required
def clear_sales_history_web(request):
    if request.user.role != User.Role.CASHIER and not _is_admin_user(request.user):
        messages.warning(request, "Access restricted.")
        return redirect("stocking_dashboard")

    if request.method == "POST":
        with transaction.atomic():
            StockMovement.objects.filter(movement_type=StockMovement.SALE).delete()
            SaleItem.objects.all().delete()
            Sale.objects.all().delete()
        messages.success(request, "All store sales records have been cleared.")

    return redirect("cashier_pos")


class CashierWebCheckoutView(APIView):
    authentication_classes = [SessionAuthentication]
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
                return Response(
                    {"detail": "Each item needs product_id and quantity."},
                    status=http.HTTP_400_BAD_REQUEST,
                )
            if qty <= 0:
                return Response(
                    {"detail": "Quantities must be greater than zero."},
                    status=http.HTTP_400_BAD_REQUEST,
                )
            tier = (row.get("tier") or "any").strip().lower()
            if tier not in ("near_expiry", "fresh", "any"):
                tier = "any"
            key = (pid, tier)
            merged[key] = merged.get(key, 0) + qty

        product_ids = {pid for pid, _ in merged.keys()}

        with transaction.atomic():
            products = {p.id: p for p in Product.objects.filter(id__in=product_ids)}
            by_product = defaultdict(list)
            locked = (
                Batch.objects.select_for_update()
                .select_related("product")
                .filter(product_id__in=product_ids, quantity_remaining__gt=0)
                .order_by("expiration_date", "id")
            )
            for b in locked:
                by_product[b.product_id].append(b)

            errors, lines = [], []
            for (pid, tier), qty in merged.items():
                p = products.get(pid)
                if p is None:
                    errors.append(f"Product #{pid} no longer exists.")
                    continue
                live = by_product[pid]
                sellable = [b for b in live if b.status != EXPIRED]
                if tier == "near_expiry":
                    tier_batches = [b for b in sellable if b.status == NEAR_EXPIRY]
                    tier_label = "Near-Expiry"
                elif tier == "fresh":
                    tier_batches = [b for b in sellable if b.status != NEAR_EXPIRY]
                    tier_label = "Fresh"
                else:
                    tier_batches = sellable
                    tier_label = "Sellable"

                available = sum(b.quantity_remaining for b in tier_batches)
                if live and not sellable:
                    errors.append(f"{p.name} ({p.sku}) is EXPIRED and cannot be sold.")
                elif qty > available:
                    errors.append(
                        f"{p.name} ({p.sku}) [{tier_label}]: only {available} in stock, requested {qty}."
                    )
                else:
                    lines.append((p, tier, qty, tier_batches))

            if errors:
                return Response(
                    {"detail": "Checkout rejected.", "errors": errors},
                    status=http.HTTP_400_BAD_REQUEST,
                )

            sale = Sale.objects.create(cashier=request.user, total=Decimal("0.00"))
            total = Decimal("0.00")

            for p, tier, qty, tier_batches in lines:
                need = qty
                line_subtotal = Decimal("0.00")
                near_expiry_units = 0

                for b in tier_batches:
                    if need == 0:
                        break
                    take = min(b.quantity_remaining, need)
                    b.quantity_remaining -= take
                    b.save(update_fields=["quantity_remaining"])

                    is_discounted_batch = (b.status == NEAR_EXPIRY)
                    unit_rate = (
                        (p.price * Decimal("0.95")).quantize(Decimal("0.01"))
                        if is_discounted_batch
                        else p.price
                    )
                    if is_discounted_batch:
                        near_expiry_units += take

                    line_subtotal += unit_rate * take
                    note_suffix = " (5% Near-Expiry Discount)" if is_discounted_batch else ""
                    StockMovement.objects.create(
                        movement_type=StockMovement.SALE,
                        product=p,
                        batch=b,
                        quantity=take,
                        notes=f"Sale #{sale.id}{note_suffix}",
                        sale=sale,
                        user=request.user,
                    )
                    need -= take

                effective_unit_price = (line_subtotal / Decimal(qty)).quantize(Decimal("0.01"))
                display_name = f"{p.name} (5% Near-Expiry)" if near_expiry_units > 0 else p.name
                SaleItem.objects.create(
                    sale=sale,
                    product=p,
                    sku=p.sku,
                    product_name=display_name,
                    quantity=qty,
                    unit_price=effective_unit_price,
                    subtotal=line_subtotal,
                )
                total += line_subtotal

            sale.total = total.quantize(Decimal("0.01"))
            sale.save(update_fields=["total"])

        return Response(SaleSerializer(sale).data, status=http.HTTP_201_CREATED)


cashier_checkout_web = CashierWebCheckoutView.as_view()