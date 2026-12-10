from django.urls import path

from . import web_views

urlpatterns = [
    path("login/", web_views.portal_login, name="portal_login"),
    path("logout/", web_views.portal_logout, name="portal_logout"),
    path("admin/create-account/", web_views.admin_create_account_view, name="admin_create_account"),
    path("cashier/", web_views.cashier_pos, name="cashier_pos"),
    path("cashier/checkout/", web_views.cashier_checkout_web, name="cashier_checkout_web"),
    path("pos/sales/download/", web_views.download_sales_report_web, name="download_sales_report_web"),
    path("stocking/", web_views.stocking_dashboard, name="stocking_dashboard"),
    path("stocking/adjust/", web_views.adjust_stock_web, name="adjust_stock_web"),
    path("stocking/dispose-expired/", web_views.dispose_expired_web, name="dispose_expired_web"),
    path("stocking/dispose/<int:batch_id>/", web_views.dispose_single_batch_web, name="dispose_single_batch_web"),
    path("stocking/disposal/download/", web_views.download_disposal_report_web, name="download_disposal_report_web"),
    path("pos/sales/clear/", web_views.clear_sales_history_web, name="clear_sales_history_web"),
]