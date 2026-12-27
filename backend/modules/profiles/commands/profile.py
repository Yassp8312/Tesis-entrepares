"""M02: sustitución atómica del perfil propio con historia de formación."""

from decimal import Decimal

from django.db import connection

from core.contacts import normalize_contacts
from core.problems import Problem, invalid
from modules.profiles.models import Contact, Education, Merit, Profile


def replace_profile(*, account_id, data, now):
    """El coordinador retiene la cuenta y comprobó los catálogos referidos."""
    if not connection.in_atomic_block:
        raise RuntimeError("El perfil requiere la transacción del coordinador.")
    contacts = normalize_contacts(data["contacts"])
    if not any(item["is_visible"] for item in contacts):
        raise invalid("contacts", "visible_required", "Deja visible al menos un contacto.")
    keys = [
        (row["discipline_id"], row["institution_id"], row["condition"])
        for row in data["educations"]
    ]
    if len(set(keys)) != len(keys):
        raise invalid("educations", "duplicate", "Hay una formación repetida.")

    profile = Profile.objects.select_for_update().filter(account_id=account_id).first()
    expected = data["expected_updated_at"]
    if (profile.updated_at if profile else None) != expected:
        raise Problem("VERSION_CONFLICT")
    created = profile is None
    if created:
        profile = Profile(account_id=account_id)
    for name in ("full_name", "bio", "experience_summary", "interests"):
        setattr(profile, name, data[name])
    years = data["experience_years"]
    profile.experience_years = Decimal(years) if years is not None else None
    profile.save()

    current = {
        (row.discipline_id, row.institution_id, row.condition): row
        for row in Education.objects.select_for_update().filter(
            profile=profile, ended_at__isnull=True
        )
    }
    for key, row in current.items():
        if key not in keys:
            row.ended_at = now
            row.save(update_fields=("ended_at",))
    for discipline_id, institution_id, condition in keys:
        if (discipline_id, institution_id, condition) not in current:
            Education.objects.create(
                profile=profile,
                discipline_id=discipline_id,
                institution_id=institution_id,
                condition=condition,
            )

    stored = {(row.kind, row.value): row for row in Contact.objects.filter(profile=profile)}
    wanted = {(item["kind"], item["value"]) for item in contacts}
    Contact.objects.filter(
        pk__in=[row.pk for key, row in stored.items() if key not in wanted]
    ).delete()
    for order, item in enumerate(contacts):
        row = stored.get((item["kind"], item["value"])) or Contact(
            profile=profile, kind=item["kind"], value=item["value"]
        )
        row.label, row.is_visible, row.sort_order = item["label"], item["is_visible"], order
        row.save()

    Merit.objects.filter(profile=profile).delete()
    for item in data["merits"]:
        Merit.objects.create(profile=profile, **item)
    return profile.pk, created
