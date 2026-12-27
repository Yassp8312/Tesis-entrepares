"""Reglas puras de calendario y de vías externas; sin base ni reloj del sistema."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from core.calendar import expiry_after_months, local_days_before
from core.contacts import external_url, normalize_contact, normalize_contacts
from core.paging import paginate
from core.problems import Problem

ZONE = "America/Havana"


@pytest.mark.parametrize(
    "now,last_day",
    [
        ("2027-01-15T12:00:00", "2027-02-15"),
        ("2027-01-31T12:00:00", "2027-02-28"),
        ("2028-01-31T12:00:00", "2028-02-29"),
        ("2026-12-31T23:59:59", "2027-01-31"),
        ("2027-02-13T23:30:00", "2027-03-13"),
        ("2027-10-07T00:10:00", "2027-11-07"),
    ],
)
def test_validity_covers_the_same_local_day_of_the_next_month(now, last_day):
    # La hora local se interpreta con la zona vigente, sin fijar su desplazamiento.
    now = datetime.fromisoformat(now).replace(tzinfo=ZoneInfo(ZONE))
    expiry = expiry_after_months(now=now, months=1, zone=ZONE)
    before = datetime.fromtimestamp(expiry.timestamp() - 1, ZoneInfo(ZONE))
    assert before.date().isoformat() == last_day
    after = expiry.astimezone(ZoneInfo(ZONE))
    assert after.date() > before.date() or after.hour in (0, 1)


def test_month_starts_on_the_extension_day_and_does_not_accumulate():
    first = expiry_after_months(now=datetime(2027, 3, 1, 15, tzinfo=UTC), months=1, zone=ZONE)
    renewed = expiry_after_months(now=datetime(2027, 3, 20, 15, tzinfo=UTC), months=1, zone=ZONE)
    assert (renewed - first).days == 19


def test_reminder_is_seven_local_days_before():
    expiry = expiry_after_months(now=datetime(2027, 2, 14, 17, tzinfo=UTC), months=1, zone=ZONE)
    reminder = local_days_before(instant=expiry, days=7, zone=ZONE).astimezone(ZoneInfo(ZONE))
    assert reminder.date().isoformat() == "2027-03-08"


@pytest.mark.parametrize(
    "kind,value,stored,url",
    [
        ("email", " a.b@example.org ", "a.b@example.org", "mailto:a.b@example.org"),
        ("phone", "7 837 2500", "+5378372500", "tel:+5378372500"),
        ("whatsapp", "+53 5555-1234", "+5355551234", "https://wa.me/5355551234"),
        ("telegram", "t.me/persona_x", "@persona_x", "https://t.me/persona_x"),
        ("telegram", "@persona_x", "@persona_x", "https://t.me/persona_x"),
    ],
)
def test_contacts_normalize_to_a_closed_external_scheme(kind, value, stored, url):
    assert normalize_contact(kind=kind, value=value) == stored
    assert external_url(kind=kind, value=stored) == url


@pytest.mark.parametrize(
    "kind,value",
    [
        ("email", "a@b"),
        ("email", "a@example.org?bcc=x@example.org"),
        ("email", "a b@example.org"),
        ("phone", "123"),
        ("phone", "+1234567890123456"),
        ("whatsapp", "javascript:alert(1)"),
        ("telegram", "https://evil.example/x"),
        ("telegram", "../x"),
        ("otro", "x"),
    ],
)
def test_unsafe_or_malformed_contacts_are_rejected(kind, value):
    with pytest.raises(Problem) as error:
        normalize_contact(kind=kind, value=value)
    assert error.value.code == "VALIDATION_ERROR" and error.value.issues[0][0] == "value"


def test_the_same_channel_is_detected_after_normalizing():
    rows = [{"kind": "phone", "value": "55551234"}, {"kind": "phone", "value": "+53 5555 1234"}]
    with pytest.raises(Problem) as error:
        normalize_contacts(rows)
    assert error.value.issues[0][:2] == ("contacts[1].value", "duplicate")


def test_pages_are_bounded():
    page = paginate(count=0, page=1, page_size=20, fetch=lambda a, b: pytest.fail("sin consulta"))
    assert page.results == ()
    for number, size in ((2, 20), (0, 20), (1, 101)):
        with pytest.raises(Problem):
            paginate(count=5, page=number, page_size=size, fetch=lambda a, b: ())
