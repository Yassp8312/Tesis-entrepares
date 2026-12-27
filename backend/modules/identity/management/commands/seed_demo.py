"""Carga local de demostración. Se niega a ejecutarse fuera de DEBUG."""

import getpass
import os

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError

from application.demo import seed
from config.policies import operational_policy
from core.clock import SystemClock
from core.correlation import OperationContext


class Command(BaseCommand):
    help = "Crea cuentas y contenido ficticios para recorrer Entrepares en desarrollo."

    def handle(self, *args, **options):
        if not settings.DEBUG or settings.SETTINGS_MODULE != "config.settings.development":
            raise CommandError("La demostración solo se carga en desarrollo.")
        password = os.environ.get("ENTREPARES_DEMO_PASSWORD") or getpass.getpass(
            "Contraseña para las cuentas de demostración: "
        )
        try:
            validate_password(password)
            emails = seed(
                password=password,
                policy=operational_policy(),
                operation=OperationContext.start(clock=SystemClock()),
            )
        except (ValidationError, IntegrityError):
            raise CommandError(
                "No se cargó nada: la contraseña es débil o la demostración ya existe."
            ) from None
        self.stdout.write("Cuentas creadas con la contraseña indicada:")
        for email in emails:
            self.stdout.write("  " + email)
