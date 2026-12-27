"""Cálculo de calendario local; la regla adoptada y su duración las aporta el servidor."""

from calendar import monthrange
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from core.clock import as_utc


def add_months(day, months):
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return day.replace(year=year, month=month, day=min(day.day, monthrange(year, month)[1]))


def end_of_local_day(day, zone):
    """Primer instante posterior al día local completo, válido también en cambios de hora."""
    return datetime.combine(day + timedelta(days=1), time(), tzinfo=ZoneInfo(zone)).astimezone(UTC)


def expiry_after_months(*, now, months, zone):
    """Mismo día del mes siguiente, o su último día; incluye ese día local completo."""
    return end_of_local_day(add_months(as_utc(now).astimezone(ZoneInfo(zone)).date(), months), zone)


def local_days_before(*, instant, days, zone):
    local = as_utc(instant).astimezone(ZoneInfo(zone))
    return (
        (local.replace(tzinfo=None) - timedelta(days=days))
        .replace(tzinfo=ZoneInfo(zone))
        .astimezone(UTC)
    )
