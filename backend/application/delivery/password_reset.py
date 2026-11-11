"""El enlace de restablecimiento solo se prepara en memoria y para el destino vigente."""

from urllib.parse import quote

from application.delivery.sources import DeliveryTemplate
from modules.identity.contracts.password_reset import InvalidPasswordReset
from modules.identity.selectors.confirmation import lock_confirmation_data
from modules.identity.selectors.delivery import get_challenge_owner
from modules.identity.selectors.password_reset import lock_reset_credentials
from modules.notifications.contracts.delivery import RenderedEmail
from modules.notifications.contracts.identity import PASSWORD_RESET_TEMPLATE


def password_reset_template(*, signer, origin):
    def render(context):
        if context.source_kind != "challenge" or context.purpose != "password_reset":
            raise InvalidPasswordReset()
        owner = get_challenge_owner(challenge_id=context.source_id)
        data = (
            lock_confirmation_data(challenge_id=context.source_id, account_id=owner)
            if owner
            else None
        )
        credentials = lock_reset_credentials(account_id=owner) if owner else None
        if data is None or credentials is None or data.key_version != context.key_version:
            raise InvalidPasswordReset()
        token = signer.issue(data, credentials)
        link = origin + "/nueva-contrasena#token=" + quote(token, safe="")
        return RenderedEmail(
            "Restablece tu contraseña en Entrepares",
            "Para elegir una contraseña nueva, abre este enlace y confirma la operación:\n\n"
            + link
            + "\n\nEl enlace es de un solo uso y vence el "
            + data.expires_at.isoformat()
            + ".\nSi no lo solicitaste, ignora este correo; tu contraseña no cambia por recibirlo.",
        )

    return DeliveryTemplate(
        PASSWORD_RESET_TEMPLATE,
        "challenge",
        render,
        purpose="password_reset",
        key_versions=signer.versions,
    )
