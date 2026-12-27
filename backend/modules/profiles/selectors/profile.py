"""M02: perfil propio y bolsa. Las proyecciones ajenas excluyen contactos ocultos."""

from django.db.models import Exists, OuterRef, Q
from django.db.models.functions import Lower

from core.contacts import external_url
from core.paging import paginate
from modules.profiles.models import Contact, Education, Profile
from modules.text_search import Fold, pattern


def _contact(row):
    return {
        "kind": row.kind,
        "value": row.value,
        "label": row.label,
        "external_url": external_url(kind=row.kind, value=row.value),
    }


def _educations(profile_ids):
    result = {pk: [] for pk in profile_ids}
    for row in Education.objects.filter(profile_id__in=result, ended_at__isnull=True).order_by(
        "created_at", "pk"
    ):
        result[row.profile_id].append(
            {
                "id": row.pk,
                "discipline_id": row.discipline_id,
                "institution_id": row.institution_id,
                "condition": row.condition,
            }
        )
    return result


def _detail(profile, *, own):
    contacts = profile.contacts.order_by("sort_order", "pk")
    if not own:
        contacts = contacts.filter(is_visible=True)
    years = profile.experience_years
    return {
        "id": profile.pk,
        "account_id": profile.account_id,
        "full_name": profile.full_name,
        "bio": profile.bio,
        "experience_summary": profile.experience_summary,
        "experience_years": f"{years:.1f}" if years is not None else None,
        "interests": profile.interests,
        "updated_at": profile.updated_at,
        "educations": _educations([profile.pk])[profile.pk],
        "merits": [
            {"title": row.title, "description": row.description, "awarded_on": row.awarded_on}
            for row in profile.declared_merits.order_by("created_at", "pk")
        ],
        "contacts": [
            {**_contact(row), "id": row.pk, "is_visible": row.is_visible} if own else _contact(row)
            for row in contacts
        ],
    }


def get_own_profile(*, account_id):
    profile = Profile.objects.filter(account_id=account_id).first()
    return _detail(profile, own=True) if profile else None


def _complete():
    return Profile.objects.filter(
        Exists(Education.objects.filter(profile_id=OuterRef("pk"), ended_at__isnull=True)),
        Exists(Contact.objects.filter(profile_id=OuterRef("pk"), is_visible=True)),
        account__is_active=True,
    )


def get_directory_profile(*, profile_id):
    """Solo perfiles completos; el llamador ya autorizó el acceso a la bolsa."""
    profile = _complete().filter(pk=profile_id).first()
    return _detail(profile, own=False) if profile else None


def list_directory(
    *,
    q=None,
    discipline_id=None,
    institution_id=None,
    condition=None,
    account_ids=None,
    page,
    page_size,
):
    rows = _complete()
    education = Education.objects.filter(profile_id=OuterRef("pk"), ended_at__isnull=True)
    # Los tres filtros se aplican a una misma formación, no a combinaciones cruzadas.
    filters = {
        key: value
        for key, value in {
            "discipline_id": discipline_id,
            "institution_id": institution_id,
            "condition": condition,
        }.items()
        if value
    }
    if filters:
        rows = rows.filter(Exists(education.filter(**filters)))
    if account_ids is not None:
        rows = rows.filter(account_id__in=account_ids)
    if q:
        text = pattern(q)
        rows = rows.alias(name_text=Fold("full_name"), interest_text=Fold("interests")).filter(
            Q(name_text__contains=text)
            | Q(interest_text__contains=text)
            | Exists(
                education.alias(discipline_text=Fold("discipline__name")).filter(
                    discipline_text__contains=text
                )
            )
        )
    rows = rows.order_by(Lower("full_name"), "pk")

    def fetch(start, stop):
        selected = list(rows[start:stop])
        educations = _educations([row.pk for row in selected])
        return [
            {
                "id": row.pk,
                "account_id": row.account_id,
                "full_name": row.full_name,
                "bio": row.bio,
                "educations": educations[row.pk],
            }
            for row in selected
        ]

    return paginate(count=rows.count(), page=page, page_size=page_size, fetch=fetch)


def profile_names(account_ids):
    return dict(
        Profile.objects.filter(account_id__in=set(account_ids)).values_list(
            "account_id", "full_name"
        )
    )
