"""Operaciones habilitadas; registro/login esperan límites compartidos SP03-T09."""

from django.urls import path

from api.v1.access_state import OwnAccessStateView
from api.v1.sessions import AccountSelfView, CsrfBootstrapView, LogoutView

app_name = "v1"
urlpatterns = [
    path("auth/csrf/", CsrfBootstrapView.as_view(), name="csrf_bootstrap"),
    path("auth/logout/", LogoutView.as_view(), name="session_logout"),
    path("me/", AccountSelfView.as_view(), name="account_self"),
    path("me/access/", OwnAccessStateView.as_view(), name="access_state"),
]
