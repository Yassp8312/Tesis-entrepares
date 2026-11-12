from django.core.management.base import BaseCommand, CommandError

from modules.identity.commands.attempt_limits import prune_attempt_buckets


class Command(BaseCommand):
    help = "Elimina un lote de contadores vencidos hace más de una hora; solo informa el recuento."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=1000)

    def handle(self, *args, **options):
        try:
            removed = prune_attempt_buckets(limit=options["limit"])
        except Exception:
            raise CommandError("No se pudo completar la limpieza de contadores.") from None
        self.stdout.write(f"Contadores eliminados: {removed}.")
