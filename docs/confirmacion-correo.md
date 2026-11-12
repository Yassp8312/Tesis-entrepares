# Confirmación del correo: SP03-T04

Actualización SP03-T09: se publican las variantes de API con permisos explícitos y [límites compartidos de identidad](limites-identidad.md). Las bases de los adaptadores conservan la denegación predeterminada; las condiciones de cada caso siguen vigentes. La conexión de las pantallas reales continúa en T10. Los resultados y estados descritos más abajo conservan su carácter histórico del incremento original.

Implementación de API006 y API007, coordinada por `application/identity/confirmation.py`. M01 escribe T02; M03 escribe T12 cuando corresponde; M09 conserva la intención T35 y M10 su evidencia mínima. No se añaden tablas, migraciones o dependencias.

## Solicitud y consumo

`POST /me/email-confirmations/` obtiene cuenta y dirección de la sesión vigente; el cuerpo cerrado no admite destinatario, cuenta, dominio o parámetros de política. Devuelve 202 con `Message`. Una dirección ya confirmada no genera otra intención. Para una comprobación vigente creada hace menos de 60 segundos se conserva la misma intención, sin prolongar el vencimiento ni repetir el envío. A partir de ese intervalo se invalidan las comprobaciones de confirmación anteriores aún pendientes y se crea una nueva de 24 horas, con auditoría y salida persistente. No se invalidan comprobaciones de restablecimiento de contraseña.

`POST /auth/email-confirmations/consume/` recibe únicamente `{token}`. Permite consumo sin sesión una vez habilitado su adaptador, exige CSRF y no inicia sesión. Una firma válida identifica la cuenta de la comprobación, independientemente de quién tenga una sesión abierta en el navegador. El resultado contiene exclusivamente `email_confirmed`, `personal_verified` y `automatic_verification_applied`.

Ambos adaptadores conservan la denegación predeterminada y **todavía no se registran en el URLConf público**. Las pruebas habilitan subclases en un URLConf aislado. La publicación requiere los límites compartidos de SP03-T09; SP03-T10 integrará las pantallas. Las rutas públicas actuales de CSRF, salida y consulta propia se conservan.

## Firma, versiones y privacidad

Se utiliza `django.core.signing.Signer`, con un salt exclusivo de confirmación y versión. El contenido firmado liga UUID de comprobación, cuenta, dirección exacta, finalidad, vencimiento y versión. No se reutiliza para restablecer contraseñas. El prefijo permite seleccionar una versión explícitamente admitida; la firma se comprueba antes de interpretar sus datos. No se usan fallbacks implícitos de Django ni una implementación criptográfica propia.

`EMAIL_CONFIRMATION_SIGNING_KEYS` es un anillo de claves de configuración, con `EMAIL_CONFIRMATION_ACTIVE_KEY_VERSION`. La base inicial utiliza `v1` y la clave secreta Django, con separación por salt. Las claves permanecen fuera de la BD y de Git. Para rotar, configurar versiones distintas en todos los procesos, conservar temporalmente las necesarias para enlaces pendientes y finalmente retirarlas. Cambiar la clave de una versión invalida sus enlaces pendientes. El código del registro inicial T02 conserva su versión técnica v1: coordinar su política antes de cambiar la versión activa en despliegue. No se invalida el hecho histórico de haber confirmado un correo por retirar después una clave.

Una firma autentica, pero **no cifra**: el enlace contiene información privada y concede la posibilidad de confirmar esa dirección. Solo vive en memoria y en el mensaje dirigido al destinatario; no se devuelve por API ni se guarda en payload, auditoría, registros o intentos. Los DTO ocultan dirección y secretos de `repr`.

## Tiempo y transacciones

La firma por sí sola no consume ni prueba vigencia actual. El caso bloquea cuenta, dominio cuando aplica y comprobación; consulta el reloj después de esperar y contrasta dirección actual, snapshot, finalidad, versión, vencimiento firmado, creación, consumo e invalidación. Se admite `created_at <= now < expires_at`. Dirección modificada, token alterado, otro titular, estado ajeno, finalidad distinta, consumo repetido o caducidad producen el mismo conflicto, sin cambios parciales.

Consumo, respaldo aplicable y auditoría comparten una transacción PostgreSQL. Una excepción revierte todos sus registros. Una transacción exterior puede revertir un resultado ya retornado; la respuesta exitosa del caso no garantiza por sí sola el commit exterior. Los futuros escritores de dirección, reconocimiento o respaldo deben conservar el orden de anclas y releer los hechos actuales.

## PB03 y respaldo institucional

`EMAIL_CONFIRMATION_DOMAIN_PROCEDURE` permanece vacío por omisión. Solo debe configurarse con una referencia al procedimiento PB03 acreditado; **el código no acredita autoridades ni aprueba PB03**. Su ausencia o una configuración no válida impide únicamente aplicar respaldo automático, sin impedir confirmar el correo.

El dominio se normaliza a ASCII/IDNA y minúsculas y se busca por igualdad exacta en T11. No se admiten coincidencias por sufijo, subdominio implícito, universidad declarada o un campo del cliente. El dominio debe estar reconocido, con decisor, fecha no futura y referencia privada de evidencia. Si corresponde, M03 crea el respaldo aprobado ligado mediante FK compuesta a la cuenta y a la comprobación consumida; el decisor de esa automatización es el sistema, no un profesor inventado.

`personal_verified` se lee de los respaldos aprobados actuales; `automatic_verification_applied` indica exclusivamente si este consumo creó uno. La confirmación no concede afiliación, méritos, distinción de investigador, representación o capacidades. Reconocer un dominio posteriormente no ejecuta una aprobación retroactiva de cuentas previamente confirmadas. La revisión académica se desarrolla en sus tareas correspondientes.

## Salida persistente y configuración

La plantilla funcional `identity.email_confirmation.v1` se registra en `deliver_outbox`. El comando valida primero firma y origen; con configuración ausente devuelve un error técnico sin reclamar ni deteriorar la cola. Con configuración válida conserva el ejecutor de SP02-T15: preparación transaccional, transporte fuera de transacción y cierre con fencing. SMTP puede tener resultado incierto: no se promete recepción o envío exactamente una vez.

Configurar `EMAIL_CONFIRMATION_PUBLIC_ORIGIN` con el origen HTTPS explícito, sin credenciales, ruta, consulta o fragmento. DEBUG admite HTTP exclusivamente en loopback. No se construyen enlaces a partir del Host o encabezados del cliente. En desarrollo el backend `locmem` no envía correo externo; configurar un SMTP real pertenece al despliegue.

El enlace usa `/confirmar-correo#token=...`: el fragmento no viaja en la petición HTTP inicial. La futura integración de SP03-T10 debe extraerlo y retirarlo del historial antes del POST, conservarlo solo en memoria y requerir la acción explícita de la persona. Hasta esa integración la plantilla no constituye una pantalla pública operativa. Un correo preparado antes de una invalidación concurrente podría contener un enlace que ya no sea utilizable; el consumo vuelve a validar su estado.

## Comprobaciones

La evidencia versionada se conserva en [confirmacion-correo.json](evidencias/confirmacion-correo.json). Los ensayos emplean datos sintéticos, transporte en memoria y la base efímera identificada; no se envía a participantes reales ni se acreditan resultados del piloto. Se preservan las siete fuentes originales de diseño y los bloqueos de dependencias. El siguiente trabajo es SP03-T05, restablecimiento de contraseña por correo.

Continuidad: SP03-T05 incorpora [restablecimiento de contraseña](restablecimiento-contrasena.md), con finalidad, firma, claves e intención separadas. `deliver_outbox` reconoce ambas plantillas funcionales y valida su configuración antes de reclamar; la evidencia de T04 se conserva como resultado histórico.
