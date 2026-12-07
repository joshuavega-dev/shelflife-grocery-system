from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (BatchViewSet, CheckoutView, LoginView, LogoutView,
                    ProductViewSet, SaleViewSet, StockRequestViewSet,
                    UserManagementViewSet)

router = DefaultRouter()
router.register("products", ProductViewSet, basename="product")
router.register("batches", BatchViewSet, basename="batch")
router.register("stock-requests", StockRequestViewSet, basename="stock-request")
router.register("sales", SaleViewSet, basename="sale")
router.register("users", UserManagementViewSet, basename="staff-user")

urlpatterns = [
    path("auth/login/", LoginView.as_view(), name="api-login"),
    path("auth/logout/", LogoutView.as_view(), name="api-logout"),
    path("checkout/", CheckoutView.as_view(), name="api-checkout"),
    path("", include(router.urls)),
]