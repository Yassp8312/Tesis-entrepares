"""Prepara el catálogo de capacidades tras migrar; repetible y sin conceder facultades."""

from django.core.management.base import BaseCommand
from django.db import transaction

from modules.access.commands.grants import sync_capabilities


class Command(BaseCommand):
    help = "Registra el catálogo adoptado de capacidades. No crea concesiones."

    def handle(self, *args, **options):
        with transaction.atomic():
            changed = sync_capabilities()
        self.stdout.write(f"Capacidades actualizadas: {changed}")
