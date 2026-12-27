"""SP11: vencimiento, aviso de siete días y salida con reloj controlado."""

from datetime import timedelta
from io import StringIO

import pytest
from django.core import mail
from django.core.management import CommandError, call_command

from api.tests.business import configure, session
from application import opportunities
from application.delivery.expiry_reminder import expiry_reminder_template
from application.delivery.transports import DjangoEmailTransport
from application.delivery.worker import OutboxWorker
from application.tests.test_access_state_postgresql import organization, verification
from application.tests.test_business_concurrency_postgresql import CONTENT, account
from core.clock import FixedClock
from core.correlation import OperationContext
from modules.audit.models import AuditEvent
from modules.notifications.models import Notice, OutboxMessage
from modules.opportunities.models import Opportunity
from modules.organizations.models import Representation

from .test_password_reset import NOW

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]


def at(days=0):
    return OperationContext.start(clock=FixedClock(NOW + timedelta(days=days)))


def deliver(days):
    worker = OutboxWorker(
        transport=DjangoEmailTransport(),
        templates=(expiry_reminder_template(origin="https://entrepares.example"),),
    )
    return worker.run_once(operation=at(days)).status


@pytest.fixture
def owner(settings):
    configure(settings)
    settings.DEFAULT_FROM_EMAIL = "no-reply@example.invalid"
    person = account("titular")
    verification(person)
    return person


def publish(person, **kwargs):
    row = opportunities.publish(session(person, FixedClock(NOW)), **CONTENT, **kwargs)
    return Opportunity.objects.get(pk=row["id"])


def test_reminder_reaches_the_owner_once(owner):
    row = publish(owner)
    assert opportunities.prepare_due_notices(at(10)) == 0
    assert opportunities.prepare_due_notices(at(25)) == 1
    assert opportunities.prepare_due_notices(at(25)) == 0
    assert deliver(25) == "accepted" and deliver(25) == "empty"
    message = mail.outbox[0]
    assert message.to == [owner.email] and row.title in message.body
    assert f"https://entrepares.example/mis-oportunidades/{row.pk}" in message.body


def test_extension_invalidates_an_already_prepared_reminder(owner):
    row = publish(owner)
    opportunities.prepare_due_notices(at(25))
    opportunities.change_validity(
        session(owner, FixedClock(NOW + timedelta(days=25))),
        action="extend",
        opportunity_id=row.pk,
        expected_version=1,
    )
    assert OutboxMessage.objects.get().status == "cancelled"
    assert deliver(25) == "empty" and mail.outbox == []
    assert Notice.objects.get(cancelled_at=None).validity_revision == 2


def test_every_current_representative_receives_the_entity_reminder(owner):
    entity, _, _ = organization(owner)
    second, former = account("segunda"), account("retirada")
    Representation.objects.create(
        organization=entity, account=second, granted_by=owner, created_at=NOW
    )
    Representation.objects.create(
        organization=entity,
        account=former,
        granted_by=owner,
        created_at=NOW,
        revoked_at=NOW,
        revoked_by=owner,
    )
    publish(owner, organization_id=entity.pk)
    assert opportunities.prepare_due_notices(at(25)) == 2
    assert [deliver(25), deliver(25), deliver(25)] == ["accepted", "accepted", "empty"]
    assert {item.to[0] for item in mail.outbox} == {owner.email, second.email}


def test_overdue_is_recorded_once_by_the_system(owner):
    row = publish(owner)
    assert opportunities.expire_due(at(20)) == 0
    assert opportunities.expire_due(at(40)) == 1
    assert opportunities.expire_due(at(40)) == 0
    row.refresh_from_db()
    assert (row.lifecycle, row.validity_revision) == ("expired", 2)
    event = row.lifecycle_events.get(event_kind="expire")
    assert event.actor_id is None and not Notice.objects.filter(cancelled_at=None).exists()
    assert AuditEvent.objects.get(action_code="opportunities.expire").actor_kind == "system"


def test_hidden_content_does_not_send_reminders(owner):
    row = publish(owner)
    Opportunity.objects.filter(pk=row.pk).update(visibility="hidden")
    assert opportunities.prepare_due_notices(at(25)) == 0
    assert Notice.objects.get().cancelled_at is not None


def test_command_reports_counts_without_private_data(owner):
    publish(owner)
    output = StringIO()
    call_command("run_scheduled_tasks", "--without-delivery", stdout=output)
    assert '"expired"' in output.getvalue() and owner.email not in output.getvalue()
    with pytest.raises(CommandError):
        call_command("run_scheduled_tasks", "--limit", "0")
    with pytest.raises(CommandError):
        call_command("seed_demo")
