from django.urls import path
from .views import live, ready
from identity.api import AddressDefaultView, AddressDetailView, AddressListView, DeletionRequestDetailView, DeletionRequestView, MeView, WechatSessionView
from identity.phone import PhoneCodeView, PhoneSessionView, PhonePasswordSessionView, PhonePasswordView, PhoneSessionRevokeView
from staff.api import StaffAuditView, StaffGrantView, StaffMeView, StaffSessionView
from inventory.api import AvailabilityView, StaffAdjustmentView, StaffInventoryView, StaffReceiptView
from shipping.api import PickupPointsView, RegionAvailabilityView, ShippingQuoteView, StaffPointsView, StaffTemplatesView
from catalog.api import CategoriesView, ProductDetailView, CategoryView, ProductView, ProductStatusView, ProductsView, HomeView, StaffHomeView

urlpatterns = [path("api/v1/health/live/", live), path("api/v1/health/ready/", ready)]
urlpatterns += [
    path("api/v1/categories", CategoriesView.as_view()),
    path("api/v1/products", ProductsView.as_view()),
    path("api/v1/home", HomeView.as_view()),
    path("api/v1/staff/home", StaffHomeView.as_view()),
    path("api/v1/products/<int:id>", ProductDetailView.as_view()),
    path("api/v1/staff/categories", CategoryView.as_view()),
    path("api/v1/staff/categories/<int:id>", CategoryView.as_view()),
    path("api/v1/staff/products", ProductView.as_view()),
    path("api/v1/staff/products/<int:id>", ProductView.as_view()),
    path("api/v1/staff/products/<int:id>/<str:action>", ProductStatusView.as_view()),
    path("api/v1/auth/wechat/sessions", WechatSessionView.as_view()),
    path("api/v1/auth/phone/codes", PhoneCodeView.as_view()),
    path("api/v1/auth/phone/sessions", PhoneSessionView.as_view()),
    path("api/v1/auth/phone/password-sessions", PhonePasswordSessionView.as_view()),
    path("api/v1/auth/phone/sessions/revoke", PhoneSessionRevokeView.as_view()),
    path("api/v1/me/password", PhonePasswordView.as_view()),
    path("api/v1/me", MeView.as_view()),
    path("api/v1/me/addresses", AddressListView.as_view()),
    path("api/v1/me/addresses/<int:id>", AddressDetailView.as_view()),
    path("api/v1/me/addresses/<int:id>/default", AddressDefaultView.as_view()),
    path("api/v1/me/deletion-requests", DeletionRequestView.as_view()),
    path("api/v1/me/deletion-requests/<int:id>", DeletionRequestDetailView.as_view()),
    path("api/v1/staff/sessions", StaffSessionView.as_view()),
    path("api/v1/staff/me", StaffMeView.as_view()),
    path("api/v1/staff/grants/<int:id>", StaffGrantView.as_view()),
    path("api/v1/staff/audit", StaffAuditView.as_view()),
    path("api/v1/inventory/skus/<str:sku_id>/availability", AvailabilityView.as_view()),
    path("api/v1/staff/inventory/skus/<str:sku_id>", StaffInventoryView.as_view()),
    path("api/v1/staff/inventory/receipts", StaffReceiptView.as_view()),
    path("api/v1/staff/inventory/adjustments", StaffAdjustmentView.as_view()),
    path("api/v1/shipping/regions/<str:region_code>/availability", RegionAvailabilityView.as_view()),
    path("api/v1/shipping/quotes", ShippingQuoteView.as_view()),
    path("api/v1/pickup-points", PickupPointsView.as_view()),
    path("api/v1/staff/shipping/templates", StaffTemplatesView.as_view()),
    path("api/v1/staff/shipping/templates/<int:id>", StaffTemplatesView.as_view()),
    path("api/v1/staff/pickup-points", StaffPointsView.as_view()),
    path("api/v1/staff/pickup-points/<int:id>", StaffPointsView.as_view()),
]
