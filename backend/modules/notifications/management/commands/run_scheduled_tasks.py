"""SYS01 y SYS02 en un solo lote finito, para cron o el planificador del proveedor."""

import json

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from application.opportunities import expire_due, prepare_due_notices
from core.clock import SystemClock
from core.correlation import OperationContext


class Command(BaseCommand):
    help = "Registra vencimientos, prepara avisos y procesa la salida. Puede repetirse."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=500)
        parser.add_argument("--without-delivery", action="store_true")

    def handle(self, *args, **options):
        limit = options["limit"]
        if not 1 <= limit <= 1000:
            raise CommandError("El límite debe estar entre 1 y 1000.")
        operation = OperationContext.start(clock=SystemClock())
        started = operation.now()
        try:
            result = {
                "started_at": started.isoformat(),
                "expired": expire_due(operation, limit=limit),
                "prepared": prepare_due_notices(operation, limit=limit),
            }
        except Exception:
            raise CommandError(
                "No se completó el lote programado; lo confirmado se conserva y puede repetirse."
            ) from None
        result["seconds"] = round((operation.now() - started).total_seconds(), 3)
        # El registro de esta línea permite observar la última ejecución y su demora.
        self.stdout.write(json.dumps(result, sort_keys=True))
        if not options["without_delivery"]:
            call_command("deliver_outbox", limit=min(limit, 1000), stdout=self.stdout)
