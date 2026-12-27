"""Identidad con límites compartidos y rutas de negocio con permiso por caso."""

from django.urls import path

from api.v1.access_state import OwnAccessStateView
from api.v1.business_urls import urlpatterns as business_urls
from api.v1.identity_routes import (
    AuthorizedRecoveryDecision,
    AuthorizedRecoveryDetail,
    AuthorizedRecoveryQueue,
    PublicConfirmationConsume,
    PublicConfirmationRequest,
    PublicLogin,
    PublicRecoveryRequest,
    PublicRegistration,
    PublicResetConsume,
    PublicResetRequest,
)
from api.v1.sessions import AccountSelfView, CsrfBootstrapView, LogoutView

app_name = "v1"
urlpatterns = [
    path("auth/csrf/", CsrfBootstrapView.as_view(), name="csrf_bootstrap"),
    path("auth/logout/", LogoutView.as_view(), name="session_logout"),
    path("me/", AccountSelfView.as_view(), name="account_self"),
    path("me/access/", OwnAccessStateView.as_view(), name="access_state"),
    path("auth/register/", PublicRegistration.as_view(), name="account_register"),
    path("auth/login/", PublicLogin.as_view(), name="session_login"),
    path(
        "me/email-confirmations/",
        PublicConfirmationRequest.as_view(),
        name="email_confirmation_request",
    ),
    path(
        "auth/email-confirmations/consume/",
        PublicConfirmationConsume.as_view(),
        name="email_confirmation_consume",
    ),
    path("auth/password-resets/", PublicResetRequest.as_view(), name="password_reset_request"),
    path(
        "auth/password-resets/consume/", PublicResetConsume.as_view(), name="password_reset_consume"
    ),
    path("auth/recovery-requests/", PublicRecoveryRequest.as_view(), name="recovery_request"),
    path(
        "administration/recovery-requests/",
        AuthorizedRecoveryQueue.as_view(),
        name="recovery_review_list",
    ),
    path(
        "administration/recovery-requests/<uuid:request_id>/",
        AuthorizedRecoveryDetail.as_view(),
        name="recovery_review_detail",
    ),
    path(
        "administration/recovery-requests/<uuid:request_id>/decision/",
        AuthorizedRecoveryDecision.as_view(),
        name="recovery_decide",
    ),
    *business_urls,
]
