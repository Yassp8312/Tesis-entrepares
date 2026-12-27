"""Aviso de vencimiento: solo título, fecha y enlace a la gestión de la oportunidad."""

from zoneinfo import ZoneInfo

from application.delivery.sources import DeliveryTemplate
from modules.notifications.contracts import EXPIRY_REMINDER_TEMPLATE
from modules.notifications.contracts.delivery import RenderedEmail
from modules.opportunities.selectors.delivery import get_reminder_content


def expiry_reminder_template(*, origin, zone="America/Havana"):
    def render(context):
        data = get_reminder_content(opportunity_id=context.opportunity_id)
        # El vencimiento es el primer instante posterior al último día incluido.
        last_day = (data["expires_at"].astimezone(ZoneInfo(zone))).date()
        path = (
            f"/organizaciones/{data['owner_organization_id']}/oportunidades/"
            if data["owner_organization_id"]
            else "/mis-oportunidades/"
        )
        return RenderedEmail(
            "Tu oportunidad en Entrepares vence pronto",
            f"«{data['title']}» dejará de mostrarse el {last_day:%d/%m/%Y}.\n\n"
            "Si todavía buscas colaboración, puedes extenderla un mes desde aquí:\n\n"
            f"{origin}{path}{context.opportunity_id}\n\n"
            "Si ya no la necesitas, no tienes que hacer nada.",
        )

    return DeliveryTemplate(EXPIRY_REMINDER_TEMPLATE, "notice", render)
