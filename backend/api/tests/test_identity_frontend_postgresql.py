"""Cliente TypeScript real frente a HTTP Django, CSRF/sesiones y PostgreSQL efímero."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from django.db import transaction
from django.utils import timezone

from application.identity.password_reset import request_password_reset
from config.email_confirmation import confirmation_signer
from config.password_reset import password_reset_signer
from core.clock import SystemClock
from core.correlation import OperationContext
from modules.identity.contracts.recovery import PROCEDURE
from modules.identity.models import Account, EmailChallenge, RecoveryRequest
from modules.identity.selectors.confirmation import lock_confirmation_data
from modules.identity.selectors.password_reset import lock_reset_credentials

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]


def test_typescript_journeys_use_real_http_csrf_sessions_and_single_use_links(
    settings, live_server
):
    from datetime import timedelta

    secret = "synthetic-live-client-only-" + "x" * 64
    settings.DEBUG = True
    settings.EMAIL_CONFIRMATION_SIGNING_KEYS = {"v1": secret}
    settings.EMAIL_CONFIRMATION_ACTIVE_KEY_VERSION = "v1"
    settings.PASSWORD_RESET_SIGNING_KEYS = {"v1": secret}
    settings.PASSWORD_RESET_ACTIVE_KEY_VERSION = "v1"
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = live_server.url
    settings.PASSWORD_RESET_PUBLIC_ORIGIN = live_server.url
    settings.IDENTITY_LIMITS_SECRET = secret
    settings.IDENTITY_LIMITS_OVERRIDES = "{}"
    settings.IDENTITY_TRUSTED_PROXY_NETWORKS = []
    settings.RECOVERY_PROCEDURE = PROCEDURE
    settings.RECOVERY_TRUSTED_ROOT_IDS = []
    settings.ACCESS_TRUSTED_ROOT_IDS = []
    settings.ACCESS_POLICY_REFERENCES = "{}"
    settings.ACCESS_ALLOWED_AUDIT_TYPES = []
    password = "  Entrepares-Live-1234-Exacta  "
    new_password = "  Entrepares-Live-4567-Exacta  "
    account = Account.objects.create_user("http-synthetic@example.invalid", password)
    now = timezone.now()
    challenge = EmailChallenge.objects.create(
        account=account,
        purpose="email_confirmation",
        email_snapshot=account.email,
        key_version="v1",
        created_at=now,
        expires_at=now + timedelta(days=1),
    )
    with transaction.atomic():
        data = lock_confirmation_data(challenge_id=challenge.pk, account_id=account.pk)
        confirmation = confirmation_signer().issue(data)
    request_password_reset(
        email=account.email,
        signer=password_reset_signer(),
        operation=OperationContext.start(clock=SystemClock()),
    )
    reset = EmailChallenge.objects.get(purpose="password_reset")
    with transaction.atomic():
        credentials = lock_reset_credentials(account_id=account.pk)
        data = lock_confirmation_data(challenge_id=reset.pk, account_id=account.pk)
        reset_token = password_reset_signer().issue(data, credentials)
    root = Path(__file__).resolve().parents[3]
    executable = shutil.which("node")
    assert executable is not None, "Se requiere Node de la versión fijada en el proyecto."
    completed = subprocess.run(
        [executable, "frontend/tests/integration/identity-live.ts"],
        input=json.dumps(
            {
                "origin": live_server.url,
                "email": account.email,
                "password": password,
                "newPassword": new_password,
                "confirmation": confirmation,
                "reset": reset_token,
            }
        ),
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=root,
        timeout=90,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    assert completed.returncode == 0, completed.stdout
    result = json.loads(completed.stdout)
    assert result["ok"] and result["postRequests"] == 10
    account.refresh_from_db()
    assert account.check_password(new_password)
    assert Account.objects.count() == 2 and RecoveryRequest.objects.count() == 1
    assert EmailChallenge.objects.filter(consumed_at__isnull=False).count() == 2
    # Optativo: usa herramientas ya instaladas, sin incorporarlas a los locks
    # del producto. El recorrido HTTP anterior siempre se ejecuta.
    if os.environ.get("ENTREPARES_PLAYWRIGHT_PACKAGE"):
        # live_server antepone StaticFilesHandler al WSGI; necesita encontrar
        # el build en este ensayo optativo. Los tests HTTP solos no lo requieren.
        settings.STATICFILES_DIRS = [("entrepares", root / ".cache/web/static/entrepares")]
        browser_account = Account.objects.create_user("browser-synthetic@example.invalid", password)
        now = timezone.now()
        browser_challenge = EmailChallenge.objects.create(
            account=browser_account,
            purpose="email_confirmation",
            email_snapshot=browser_account.email,
            key_version="v1",
            created_at=now,
            expires_at=now + timedelta(days=1),
        )
        with transaction.atomic():
            data = lock_confirmation_data(
                challenge_id=browser_challenge.pk, account_id=browser_account.pk
            )
            browser_confirmation = confirmation_signer().issue(data)
        request_password_reset(
            email=browser_account.email,
            signer=password_reset_signer(),
            operation=OperationContext.start(clock=SystemClock()),
        )
        browser_reset = EmailChallenge.objects.get(
            account=browser_account, purpose="password_reset"
        )
        with transaction.atomic():
            credentials = lock_reset_credentials(account_id=browser_account.pk)
            data = lock_confirmation_data(
                challenge_id=browser_reset.pk, account_id=browser_account.pk
            )
            browser_reset_token = password_reset_signer().issue(data, credentials)
        output = Path(
            os.environ.get("ENTREPARES_BROWSER_OUTPUT", root / ".cache/sp03-t10/browser")
        ).resolve()
        assert output.is_relative_to((root / ".cache").resolve())
        browser_check = subprocess.run(
            [executable, "frontend/tests/integration/identity-browser.mjs"],
            input=json.dumps(
                {
                    "origin": live_server.url,
                    "email": browser_account.email,
                    "password": password,
                    "newPassword": new_password,
                    "confirmation": browser_confirmation,
                    "reset": browser_reset_token,
                    "output": str(output),
                }
            ),
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=root,
            timeout=300,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        assert browser_check.returncode == 0, browser_check.stdout
        assert json.loads(browser_check.stdout)["ok"]
