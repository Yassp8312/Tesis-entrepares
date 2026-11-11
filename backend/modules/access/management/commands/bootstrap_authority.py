"""No acepta credenciales o facultades por argumentos; selecciona una autorización fijada."""

import warnings
from getpass import GetPassWarning, getpass
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError

from application.bootstrap import bootstrap_authority
from config.bootstrap import load_bootstrap_authorizations
from core.correlation import OperationContext
from modules.access.contracts.bootstrap import BootstrapFailure


class Command(BaseCommand):
    help = "Aplica una designación inicial del registro privado autorizado por el despliegue."

    def add_arguments(self, parser):
        parser.add_argument("--authorization-id", type=UUID, required=True)

    def handle(self, *args, **options):
        try:
            entries = load_bootstrap_authorizations()
            spec = next(
                (entry for entry in entries if entry.grant_id == options["authorization_id"]), None
            )
            if spec is None:
                raise BootstrapFailure("configuration")
            # Nunca recurrir a lectura con eco si no hay una terminal protegida.
            with warnings.catch_warnings():
                warnings.simplefilter("error", GetPassWarning)
                password = getpass("Contraseña del operador designado: ")
            try:
                receipt = bootstrap_authority(
                    authorization=spec,
                    operator_password=password,
                    operation=OperationContext.start(),
                )
            finally:
                password = None
        except (EOFError, KeyboardInterrupt, GetPassWarning):
            raise CommandError(
                "No se pudo leer la credencial mediante una terminal protegida."
            ) from None
        except BootstrapFailure as error:
            messages = {
                "configuration": "Falta una autorización inicial válida configurada por el despliegue.",
                "credentials": "No se pudo comprobar al operador o al destinatario activo.",
                "scope": "El ámbito académico no dispone de una cadena curada válida.",
                "state": "El estado o la vigencia no permiten aplicar esta designación.",
            }
            raise CommandError(messages[error.code]) from None
        except Exception:
            raise CommandError(
                "No se completó la designación; revisa la evidencia técnica privada."
            ) from None
        self.stdout.write(
            "Designación creada."
            if receipt.created
            else "Designación existente comprobada; repetición registrada."
        )
