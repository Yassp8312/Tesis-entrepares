# Restablecimiento de contraseña por correo: SP03-T05

Actualización SP03-T09: se publican las variantes de API con permisos explícitos y [límites compartidos de identidad](limites-identidad.md). Las bases de los adaptadores conservan la denegación predeterminada; las condiciones de cada caso siguen vigentes. La conexión de las pantallas reales continúa en T10. Los resultados y estados descritos más abajo conservan su carácter histórico del incremento original.

API008 y API009 se coordinan en `application/identity/password_reset.py`. M01 es propietario de cuenta, contraseña y comprobaciones T02; M09 conserva las intenciones T35 y M10 la evidencia T37. Se reutiliza el esquema existente, sin nuevas migraciones o dependencias.

## Solicitud y destino

`POST /auth/password-resets/` recibe exclusivamente `{email}` y devuelve siempre 202 con el mismo `Message` para una dirección válida, exista o no una cuenta elegible. No devuelve identificadores, enlaces ni estado de cuenta. Los errores de formato no incluyen el valor enviado. No se promete igualdad exacta de tiempos entre caminos; los límites compartidos y la habilitación pública corresponden a SP03-T09.

El destino se comprueba contra la cuenta técnicamente activa y su dirección actual guardada. La búsqueda conserva la identidad de correo sin distinguir mayúsculas y la entrega usa esa dirección exacta, nunca un destinatario alternativo del cliente. Se requiere una contraseña utilizable. El consumo del enlace demuestra el control necesario para restablecerla y no crea una confirmación de correo ni un respaldo académico. Así se conserva la recuperación de una cuenta que todavía no completó la confirmación inicial. Recuperar sin acceso al correo se desarrolla separadamente en T06 y conserva la condición PB02.

Se utiliza una vigencia técnica inicial de 30 minutos, con política interna acotada entre uno y sesenta minutos. Durante los primeros 60 segundos de una comprobación vigente no se crea otra intención ni se prolonga su fecha. A partir de ese intervalo se invalidan las comprobaciones pendientes de `password_reset` y se crea una nueva. Las de `email_confirmation` permanecen independientes. Creación, invalidación, intención y auditoría comparten transacción.

## Firma y consumo

`POST /auth/password-resets/consume/` recibe `{token, new_password}` y devuelve 204 sin cuerpo al completar. El token se firma con `django.core.signing.Signer`, finalidad y salt propios y versiones explícitamente admitidas. Liga comprobación, cuenta, dirección exacta, finalidad, vencimiento y versión. Incluye además un comprobante generado por `PasswordResetTokenGenerator` de Django, con salt específico, ligado a la contraseña codificada y a `last_login`. No contiene la contraseña ni su hash almacenado. No se implementa una primitiva criptográfica alternativa ni se aceptan claves de fallback implícitas.

Una firma válida no basta: bajo bloqueo se releen cuenta, credencial, comprobación y destino actual. Se contrasta `created_at <= now < expires_at`, dirección, finalidad, versión, consumo e invalidación. Cambios de contraseña, dirección o inicio de sesión posteriores a la preparación del enlace invalidan su comprobante nativo. Se vuelve a consultar el reloj después de derivar la nueva contraseña para impedir confirmar si el procesamiento cruza el vencimiento.

M01 aplica los validadores y `set_password` de Django, conservando exactamente los espacios de la contraseña recibida. Guarda la nueva credencial, consume la comprobación e invalida las demás pendientes de restablecimiento dentro de la misma transacción que su auditoría. Un fallo o rollback exterior revierte todos esos cambios. Los respaldos personales, afiliación, distinción, perfiles y capacidades no se modifican.

No se inicia sesión ni se llama a `update_session_auth_hash`. Las sesiones anteriores de esa cuenta dejan de superar la comprobación nativa de Django en su siguiente solicitud, incluso si el restablecimiento se envió desde una de ellas. Las sesiones de otras personas se conservan. Un enlace repetido, de otra finalidad o incompatible produce el mismo `STATE_CONFLICT`, sin cambiar la contraseña.

## Configuración y entrega

`PASSWORD_RESET_SIGNING_KEYS` y `PASSWORD_RESET_ACTIVE_KEY_VERSION` configuran el anillo propio; inicialmente v1 usa la clave secreta Django con separación de finalidad. La rotación exige configurar versiones explícitas y coordinadas entre procesos. Retirar una clave invalida sus enlaces pendientes, no los respaldos personales. Claves y enlaces utilizables permanecen fuera de Git y de la base.

`PASSWORD_RESET_PUBLIC_ORIGIN` indica el origen HTTPS explícito. Vacío reutiliza `EMAIL_CONFIRMATION_PUBLIC_ORIGIN`. DEBUG admite HTTP solo en loopback. Se rechazan credenciales, rutas, consultas, fragmentos y delimitadores vacíos; no se usa Host o un encabezado del solicitante para construir enlaces.

La plantilla `identity.password_reset.v1` se registra junto a la de confirmación en `deliver_outbox`. El comando valida configuración antes de reclamar salida. El payload contiene únicamente `challenge_id`; el enlace se prepara en memoria después de revalidar origen, titular y destino. Se entrega con el ejecutor persistente existente: transporte fuera de transacción, registro de intentos y cierre protegido por la reclamación. SMTP puede tener resultado incierto y no garantiza recepción ni entrega exactamente una vez. Las pruebas usan correo en memoria.

El enlace utiliza `/nueva-contrasena#token=...`. El fragmento no viaja en la petición HTTP inicial. T10 deberá extraerlo y retirarlo del historial, conservarlo solo en memoria y exigir una acción explícita antes del POST. La URL está firmada, no cifrada: debe tratarse como un secreto. Un mensaje preparado antes de una invalidación concurrente puede contener un enlace que el consumo rechazará.

## Límites del incremento

Los adaptadores conservan la denegación predeterminada y no se añaden al URLConf público antes de SP03-T09. Las subclases abiertas existen solo en las pruebas HTTP aisladas. El CSRF nativo se exige también sin sesión. La integración visual continúa en T10; este incremento no convierte la vista previa de identidad en un formulario conectado a producción.

Los futuros escritores de contraseña y dirección deben conservar el orden de anclas y la invalidación correspondiente de comprobaciones pendientes. La prueba nativa impide usar un enlace ya preparado con una credencial anterior; no sustituye esa disciplina para mensajes todavía en cola. Ningún procedimiento manual o autoridad institucional se aprueba por implementar esta vía técnica.

La evidencia de ejecución se registra en [restablecimiento-contrasena.json](evidencias/restablecimiento-contrasena.json). Se distingue de la evaluación con participantes del piloto.

## Referencias técnicas

- [Django 5.2: invalidación de sesiones al cambiar contraseña](https://docs.djangoproject.com/en/5.2/topics/auth/default/#session-invalidation-on-password-change).
- [Django 5.2: validación de contraseñas](https://docs.djangoproject.com/en/5.2/topics/auth/passwords/#password-validation).
- Código de `django.contrib.auth.tokens.PasswordResetTokenGenerator` de la versión 5.2.18 fijada por el repositorio, revisado durante la implementación.
