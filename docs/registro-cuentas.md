# Registro de cuentas y confirmación pendiente

Actualización SP03-T09: se publican las variantes de API con permisos explícitos y [límites compartidos de identidad](limites-identidad.md). Las bases de los adaptadores conservan la denegación predeterminada; las condiciones de cada caso siguen vigentes. La conexión de las pantallas reales continúa en T10. Los resultados y estados descritos más abajo conservan su carácter histórico del incremento original.

**SP03-T02 · 9 de noviembre de 2026.** Se implementa el caso de alta ordinaria de API002 y se prepara su adaptador HTTP. La publicación de `/api/v1/auth/register/` permanece cerrada hasta incorporar el arranque CSRF y los límites de abuso de SP03-T03/T09. Los recorridos visuales se conectarán en SP03-T10.

## Caso y propietarios

`application/identity/registration.py` coordina una transacción explícita. Recibe correo, contraseña, contexto técnico de operación y política del servidor. No acepta actor, permisos, organización, universidad, estado de verificación o banderas de administración desde un cuerpo HTTP.

1. **M01 valida y crea T01 si la dirección es nueva.** Usa la limpieza del campo de correo y el gestor existente, los validadores de contraseña configurados en Django y su derivación PBKDF2. Conserva la escritura de la dirección para entrega y los espacios exactos de la contraseña. La identidad de correo la determina la unicidad PostgreSQL `LOWER(email)`, no una comparación distinta en Python.
2. **M01 crea T02.** Bloquea el ancla de la cuenta, toma el reloj después de cualquier espera y guarda finalidad `email_confirmation`, dirección de la cuenta, versión y vencimiento. No firma, consume, autentica o concede respaldo.
3. **M10 registra T37.** El evento `identity.account.register` contiene UUID de cuenta y comprobación, correlación y estado técnico activo. El actor/contexto es sistema: documenta la automatización del servidor y no atribuye una acción autenticada a la persona que aún no ha acreditado identidad. No contiene correo, contraseña, hash, firma o relato libre.
4. **M09 guarda T35.** La intención referencia cuenta y comprobación, con destino privado y payload limitado a `challenge_id`. No ejecuta correo dentro de la transacción ni depende de un callback en memoria para conservar la intención.

Un fallo después de cualquiera de las cuatro escrituras revierte el conjunto. Si el caso está dentro de una transacción exterior, el recibo ya retornado también puede revertirse. Cada propietario escribe sus tablas; `application` no usa ORM, SQL, modelos ajenos o transporte HTTP. No se crean perfiles, concesiones, sesiones, verificaciones o distinciones como efecto lateral del registro.

El recibo público contiene únicamente el mensaje:

> Si el registro procede, recibirás indicaciones en tu correo. Si ya tienes una cuenta, puedes entrar o solicitar recuperar el acceso.

Es el mismo literal de presentación del registro preparado en T01. No contiene indicadores de existencia, UUID de cuenta/comprobación/salida, firma o enlace. El 202 es un acuse condicional; no demuestra entrega de correo o verificación institucional.

## Dirección existente y concurrencia

El propietario no consulta primero si la dirección existe: valida y deriva el hash en ambos caminos. La inserción se realiza dentro de un savepoint de la transacción del coordinador. Solo una violación PostgreSQL `23505` identificada como `uq_t01_01` se interpreta como dirección existente; otras restricciones o fallos se propagan y revierten el caso.

Para una dirección existente se retorna el mismo recibo y no se altera ningún dato de esa cuenta, su contraseña, habilitación, privilegios, comprobaciones, auditoría previa o salida. Tampoco se crea otra confirmación, se prolonga la vigencia o se reenvía un correo por repetir el registro. Esto se aplica también a cuentas deshabilitadas o con banderas técnicas. Los errores de validación dependen de la entrada, no de la existencia de la cuenta.

Las pruebas con conexiones independientes observan mediante `pg_blocking_pids` una espera real sobre la primera transacción. Si la primera confirma, la segunda conserva un solo conjunto y retorna el mismo acuse. Si la primera revierte, la segunda puede crear el conjunto; toma el instante de comprobación después de la espera para calcular su vigencia. No se utiliza un bloqueo en memoria que solo proteja un proceso.

La uniformidad comprobada corresponde al contenido y estado de respuesta, junto con una derivación de contraseña en cada camino válido. No se declara tiempo de respuesta constante. Los límites compartidos y demás protección contra abuso conservan su tarea SP03-T09 antes de abrir la operación.

## Política técnica y salida

`EmailConfirmationPolicy` es una configuración interna e inmutable. La concreción inicial utiliza **86400 segundos —24 horas— y `key_version="v1"`**. Admite una vigencia técnica acotada de 60 segundos a siete días y un identificador de versión de hasta 32 caracteres; no acepta el marcador `sample-only`. Se valida de nuevo al usarla. No se recibe desde la API ni representa una política institucional aprobada.

La versión identifica metadatos y no es una clave criptográfica. La firma, sus claves fuera de la base, construcción del enlace, finalidad, consumo y caducidad se implementarán en SP03-T04. El caso permite sustituir la configuración desde el servidor para ensayar otra vigencia o rotación, sin cambiar el cuerpo admitido.

La plantilla de intención es `identity.email_confirmation.v1`, distinta de `transaction_sample.email_confirmation`. La versión de plantilla es independiente de la versión de firma. La clave única `identity.email_confirmation:<challenge_id>` delimita una intención por comprobación; no equivale a una garantía de entrega exactamente una vez o idempotencia general de todas las peticiones.

El ejecutor SP02 puede usar esta estructura cuando tenga una plantilla funcional configurada. Su registro CLI sigue vacío en este incremento: **no debe procesarse la cola funcional esperando que ya construya enlaces**. Una plantilla desconocida produce un fallo cerrado con registro persistente, sin envío; no se presenta como una confirmación entregada. El ensayo T02 usa una plantilla y transporte exclusivamente sintéticos para demostrar que otra conexión no ve la intención antes del commit y puede procesarla después. No se integra SMTP real ni se generan firmas utilizables en ese ensayo.

## Adaptador HTTP y límites de publicación

`api/v1/identity.py` contiene `RegisterInput` y `RegistrationView`. La entrada es un objeto cerrado con correo de hasta 254 caracteres y contraseña de hasta 128. La contraseña exige tipo cadena, no admite conversión desde números/booleanos y es de solo escritura; conserva sus espacios. Los campos de privilegios o configuración y los parámetros de consulta imprevistos se rechazan.

La vista usa `JSONAPIView`, que comprueba CSRF también sin sesión, y conserva la denegación predeterminada. **No se añade a `api/v1/urls.py`.** Las pruebas publican una subclase con acceso anónimo únicamente en su URLConf aislado, junto con un arranque CSRF de prueba. La clase normal sigue denegando con CSRF válido y la URL de producción conserva 404 JSON. No se crea un atajo que deje una operación anónima abierta durante las tareas intermedias.

El adaptador devuelve 202 con `Message`, correlación de servidor y `Cache-Control: no-store`, sin iniciar sesión o emitir su cookie. Los errores del propietario se convierten en `VALIDATION_ERROR` por campo con códigos y textos públicos acotados. Los validadores de contraseña aportan solo códigos permitidos: una extensión que intente incluir la contraseña en su mensaje recibe una explicación genérica, sin publicar ese texto o sus parámetros. Los fallos inesperados usan el límite JSON existente y registran solo tipo y correlación incluso con DEBUG activo.

Escribir una dirección con un dominio reconocido no concede verificación: el registro no consulta o modifica los respaldos de M03. El ensayo incluye un dominio reconocido sintético y comprueba que la nueva persona no obtiene perfil, respaldo o concesión. El control del correo y el reconocimiento efectivo se coordinarán después, bajo PB03 y los contratos correspondientes.

## Verificación y trazabilidad

```powershell
.\scripts\probar.ps1 -Modo todas backend/application/tests/test_registration.py backend/application/tests/test_registration_postgresql.py backend/api/tests/test_registration_postgresql.py -q
.\scripts\comprobar.ps1 -ConPostgreSQL
```

Las **76 pruebas nuevas —28 sin base y 48 PostgreSQL—** cubren contrato cerrado, tipos y límites, política técnica, representaciones privadas, contraseña exacta, recibo uniforme, preservación de cuentas existentes, ausencia de privilegios y respaldo, rollback tras cada propietario y en transacción exterior, rechazo de otras restricciones únicas, dos carreras con espera real, reloj después de la espera, separación del transporte/commit y HTTP con CSRF real.

La batería HTTP comprueba además origen/referer, campos no admitidos, política de contraseña, JSON con claves duplicadas, tipo de contenido, query inesperada, métodos, ausencia de sesión, sanitización del fallo y registros sin credenciales. El primer intento corrigió una expectativa de prueba: el cierre predeterminado para un anónimo usa el código existente `AUTH_REQUIRED`, con 403. Las clases auxiliares de HTTP no se colectan como clases de pruebas. Los resultados finales dirigidos no tienen fallos ni advertencias.

La regresión general pasó **1634 pruebas del servidor —529 sin base y 1105 PostgreSQL— y 91 del cliente**, sin fallos u omisiones. Pasaron arquitectura, dependencias/bloqueos, Ruff/formato, tipos/build, Django check, collectstatic y correspondencia de migraciones. El chequeo actual de desarrollo y `migrate --check` también pasaron. Antes y después desarrollo conserva 45 tablas totales, 37 de negocio sin filas, 31 migraciones, cuatro vistas y siete FK compuestas; se eliminó la base efímera de pruebas.

El resumen y las huellas se conservan en [registro-cuentas.json](evidencias/registro-cuentas.json). No se modifican modelos, migraciones, dependencias, documentos fuente o datos de desarrollo. El arranque del PostgreSQL privado se realizó con su usuario propietario porque Windows no permite al usuario aislado crear su token restringido o comprobar ese proceso. La suite dirigida utilizó el mismo destino protegido mediante las guardas SQL de `backend/conftest.py`; las pruebas nunca usaron la base de desarrollo para insertar o retirar datos.

Trazabilidad: **WI07/WI09/WI10; API002; RF01/RF03; CU01/CU02; RNF02/03/04/14; T01/T02/T35, auditoría transversal T37; DL04/DL17; CT05/CT10 parciales**. No se declara el cierre de estos WI, de API002 como operación pública o del piloto. T03/T09 completarán sus protecciones de entrada; T04 la confirmación firmada; T10 la integración visual.

Siguiente: **SP03-T03 · Implementar sesión y CSRF**, con arranque CSRF, entrada, salida y consulta propia conforme al contrato.

Actualización SP03-T03: el [arranque CSRF](sesion-y-csrf.md) está implementado y publicado. El registro conserva su cierre hasta los límites compartidos de T09; esta guía mantiene los resultados y el alcance de T02.

Actualización SP03-T04: se implementan [firma, consumo y plantilla de confirmación](confirmacion-correo.md). El comando valida firma/origen antes de reclamar mensajes; su registro ya incluye identity.email_confirmation.v1. T02 conserva sus resultados históricos; las rutas de confirmación y su integración visual siguen en T09/T10.
