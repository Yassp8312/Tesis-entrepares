"""El enlace utilizable se crea al preparar el correo; no se persiste en la salida."""

from urllib.parse import quote

from application.delivery.sources import DeliveryTemplate
from modules.identity.contracts.confirmation import InvalidConfirmation
from modules.identity.selectors.confirmation import lock_confirmation_data
from modules.identity.selectors.delivery import get_challenge_owner
from modules.notifications.contracts.delivery import RenderedEmail
from modules.notifications.contracts.identity import EMAIL_CONFIRMATION_TEMPLATE


def email_confirmation_template(*, signer, origin):
    def render(context):
        if context.source_kind != "challenge" or context.purpose != "email_confirmation":
            raise InvalidConfirmation()
        owner = get_challenge_owner(challenge_id=context.source_id)
        data = (
            lock_confirmation_data(challenge_id=context.source_id, account_id=owner)
            if owner
            else None
        )
        if data is None or data.key_version != context.key_version:
            raise InvalidConfirmation()
        token = signer.issue(data)
        # El fragmento no se envía al servidor como parte de la URL HTTP.
        # SP03-T10 lo retirará del historial antes de enviar el POST con CSRF.
        link = origin + "/confirmar-correo#token=" + quote(token, safe="")
        return RenderedEmail(
            "Confirma tu correo en Entrepares",
            "Para confirmar el control de tu correo, abre este enlace y confirma la operación:\n\n"
            + link
            + "\n\nEl enlace solo puede utilizarse una vez y vence el "
            + data.expires_at.isoformat()
            + ".\nSi no solicitaste esta operación, ignora este correo.",
        )

    return DeliveryTemplate(
        EMAIL_CONFIRMATION_TEMPLATE,
        "challenge",
        render,
        purpose="email_confirmation",
        key_versions=signer.versions,
    )
