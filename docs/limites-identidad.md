# Límites de intentos de identidad

SP03-T09. Fecha del cliente: 11 de noviembre de 2026. WI07/WI09, M01, RNF02/RNF04/RNF14; evidencia parcial de AT02/AT18/CT10. Véanse la decisión [DA06 E04](decisiones/DA06-E04-limites-identidad.md) y la [evidencia verificable](evidencias/limites-identidad.json).

Registro, entrada, confirmación y recuperación utilizan contadores persistentes en PostgreSQL. Todos los procesos de la instalación deben compartir base, secreto y configuración. Los intentos admitidos siguen contabilizados aunque fallen las credenciales, la auditoría o la transacción del caso de uso. Alcanzar el máximo devuelve el error común `THROTTLED`, estado 429 y `Retry-After` en segundos. No suspende la cuenta ni cambia respaldos o facultades.

## Orden de admisión

La comprobación nativa explícita de CSRF y del origen precede a los contadores, también en POST anónimos. Sin CSRF válido no se ejecuta el caso ni se escriben contadores. Después se ejecutan dos fases:

1. Antes de autenticar o analizar JSON, se cobran conjuntamente los presupuestos global de red y de red/operación. Se limita el cuerpo a 64 KiB mediante una lectura acotada, antes del análisis que también puede desencadenar la autenticación de DRF.
2. Después de autenticar, comprobar permisos y validar query/cuerpo cerrados, se cobra el sujeto correspondiente: par red/correo, cuenta autenticada, correo alegado o token exacto. Solo entonces se llama al caso de uso.

El JSON inválido o demasiado grande consume la primera fase. Un rechazo en la segunda no devuelve ese consumo. Una fase denegada se revierte íntegramente: no incrementa otros contadores ni conserva nuevas filas ni prolonga el vencimiento. Se cuentan todas las solicitudes admitidas, con independencia de su resultado. Las ventanas empiezan con la primera admisión y se reinician al admitir después de vencer.

El arranque CSRF, la salida y las consultas propias de cuenta/derechos quedan fuera de estos presupuestos. Una persona con sesión válida conserva esas vías aunque haya agotado otra operación. Los límites no sustituyen la autorización por actor, contexto, acción y recurso.

## Valores iniciales y configuración

Todos los POST limitados comparten además **600 solicitudes por origen en 600 segundos**. IPv4 usa la dirección exacta; IPv6 agrupa por /64. Son parámetros técnicos iniciales que deben ajustarse con mediciones y condiciones de despliegue, sin presentarlos como umbrales validados por el piloto.

| Operación / clave | Máximo por origen | Presupuesto adicional |
| --- | --- | --- |
| Registro / `register` | 240 / 3600 s | 3 / 3600 s por par origen/correo |
| Entrada / `login` | 120 / 600 s | 10 / 600 s por par origen/correo |
| Pedir confirmación / `confirmation_request` | 120 / 600 s | 3 / 300 s por cuenta |
| Consumir confirmación / `confirmation_consume` | 120 / 600 s | 5 / 600 s por token |
| Pedir restablecimiento / `reset_request` | 120 / 600 s | 5 / 900 s por correo |
| Consumir restablecimiento / `reset_consume` | 120 / 600 s | 5 / 600 s por token |
| Pedir recuperación manual / `recovery_request` | 30 / 3600 s | 3 / 3600 s por correo alegado |
| Decidir recuperación / `recovery_decision` | 60 / 600 s | 30 / 600 s por cuenta revisora |

Los correos del contador se normalizan con `strip().casefold()` después de validar; contraseñas y tokens conservan sus valores exactos. Salvo los pares explícitos, los presupuestos de sujeto se comparten entre orígenes. Esto contiene el envío dirigido al mismo destinatario, pero permite que un tercero agote temporalmente su cuota de solicitudes. El login no bloquea globalmente una cuenta solo por conocer su correo. Las redes universitarias y móviles con NAT comparten presupuesto de origen: su efecto se debe medir antes de ampliar el piloto.

`IDENTITY_LIMITS_OVERRIDES` es un objeto JSON cerrado. Cada operación admite `[max_ip, segundos_ip, max_sujeto, segundos_sujeto]`; `global_ip`, `[max, segundos]`. Ejemplo sintético:

```dotenv
IDENTITY_LIMITS_OVERRIDES={"login":[180,600,12,600],"global_ip":[900,600]}
```

Se admiten enteros positivos, máximos de hasta 1 000 000 y ventanas de hasta 86 400 segundos. Se rechazan booleanos, claves repetidas/desconocidas, cambios de clase de sujeto y desactivación. Todos los procesos deben reiniciarse con la misma configuración. Cambiar la ventana no reescribe el vencimiento de contadores activos: se aplica al reiniciarlos. Configuración/origen inválidos devuelven `POLICY_NOT_CONFIGURED` 503; fallo de almacenamiento, `SERVICE_UNAVAILABLE` 503. Ninguno permite continuar el caso.

## Persistencia y concurrencia

M01 posee `identity_rate_bucket`, infraestructura técnica adicional a las **37 tablas de negocio T01–T37**. La migración `identity.0003_identity_rate_bucket` añade `key` —HMAC-SHA256 hexadecimal y PK—, `used` —entero entre 0 y 1 000 000— y `expires_at` con zona horaria. Incluye CHECK de forma/rango, índice de vencimiento y `default_permissions=()`: no crea un rol del producto. La instalación pasa de 45 a 46 tablas y de 31 a 32 migraciones. El contraste canónico conserva sus 37 tablas, 345 campos, 85 FK, cuatro vistas y siete FK compuestas; reconoce exactamente la tabla nueva como infraestructura.

La reserva usa un upsert que adquiere el bloqueo incluso cuando la fila existe, evitando una ventana entre insertar y bloquear en la que la limpieza pudiera retirarla. La limpieza concurrente omite esa fila mediante SKIP LOCKED.

Cada fase abre una conexión independiente a la misma base efectiva de Django, sin reutilizar la transacción de sesión/negocio. Inserta si falta y bloquea los contadores en orden por clave; obtiene una sola hora de PostgreSQL después de esperar todos los bloqueos. Comprueba todos los máximos antes de actualizar y confirma conjuntamente la fase. Las esperas por bloqueo se acotan a 2 segundos y cada sentencia a 4. La conexión siempre se cierra. La persistencia independiente es intencionada: revertir los intentos junto con un login fallido anularía la protección.

No se añade Redis, una dependencia o un microservicio. Las pruebas emplean PostgreSQL 17 real, conexiones concurrentes y dos procesos HTTP independientes. La garantía corresponde al presupuesto de una instalación compartida; no acredita capacidad nacional o defensa completa frente a denegación de servicio.

## Origen y conservación

Por defecto solo se usa `REMOTE_ADDR`. `X-Forwarded-For` se ignora salvo que el par directo pertenezca a `IDENTITY_TRUSTED_PROXY_NETWORKS`. En ese caso se recorre desde la derecha hasta el primer salto no confiado, con máximo diez saltos y 2048 caracteres. Se aceptan hasta 64 CIDR explícitos y se rechaza `/0`. El proxy autorizado debe sanear o añadir correctamente la cabecera; no deben incluirse redes de clientes entre los proxies confiados.

`IDENTITY_LIMITS_SECRET` debe ser privado, estable, de al menos 32 caracteres e idéntico en todos los procesos. Omitirlo reutiliza `DJANGO_SECRET_KEY`; una clave dedicada permite conservar los presupuestos al rotar la de Django. Rotar el secreto de límites cambia las referencias y reinicia de hecho el presupuesto posterior. Nunca se debe generar una clave diferente por worker.

Solo se guardan HMAC con separación de finalidades, recuento y vencimiento. No se almacenan IP, correo, token, contraseña o contacto en claro en esta tabla. Es seudonimización, no anonimato absoluto: quien controle el secreto puede calcular referencias de valores conocidos. Las respuestas no incluyen claves del contador. El registro común de fallos conserva correlación y tipo de excepción, sin cuerpos, cabeceras o trazas sensibles; la configuración oculta el secreto en su representación.

Las filas vencidas dejan de limitar aunque sigan físicamente. Este comando elimina un lote vencido hace más de una hora, omite filas bloqueadas e informa solo la cantidad:

```powershell
.\scripts\django.ps1 prune_identity_limits --limit 1000
```

El lote acepta 1–10 000 filas. El despliegue debe programar su ejecución periódica y ajustar frecuencia/lote al volumen observado. Este incremento no instala un planificador ni afirma eliminación automática. La limpieza no modifica cuentas, sesiones o datos de investigación.

## Publicación de API

`api/v1/identity_routes.py` compone variantes con permisos explícitos y presupuesto obligatorio. Las bases conservan la denegación predeterminada. Bajo `/api/v1/` se publican estos POST:

| Ruta | Variante |
| --- | --- |
| `auth/register/` | Registro anónimo limitado |
| `auth/login/` | Entrada anónima limitada |
| `me/email-confirmations/` | Petición con sesión |
| `auth/email-confirmations/consume/` | Consumo limitado |
| `auth/password-resets/` | Petición limitada |
| `auth/password-resets/consume/` | Consumo limitado |
| `auth/recovery-requests/` | Petición manual limitada |
| `administration/recovery-requests/{id}/decision/` | Decisión con sesión y autorización vigente |

También se publican GET de cola y detalle de recuperación para revisores autorizados, sin presupuesto de POST. Los tres adaptadores de revisión usan explícitamente `SessionAuthentication` y conservan las comprobaciones M08, procedimiento y raíces confiadas de T06. El registro valida origen/firmante configurados y crea la comprobación con su versión activa de clave.

Publicar las rutas no configura SMTP, designa revisores, acredita instituciones o aprueba políticas pendientes. Cada condición sigue afectando a su operación. Las pantallas conservan la vista previa T01: la conexión real corresponde a **SP03-T10**.

## Comprobación

La versión final pasó **230 casos dirigidos**, sin fallos u omisiones: **60 nuevos** —30 sin base, 13 PostgreSQL de propietario y 17 HTTP— y 170 de regresión. Comprenden ocho conexiones con exactamente tres admisiones para presupuesto tres; dos procesos HTTP distintos con dos admisiones y cuatro rechazos para presupuesto dos; persistencia tras rollback; reloj después de esperar; fases sin cambios parciales; integridad/expiración/limpieza; CSRF/origen; cuerpos acotados; login correcto con rotación de sesión; errores seguros; fallo de almacenamiento; firmante activo y conservación del acceso propio/salida.

El flujo general pasó **794 casos de servidor sin PostgreSQL y 91 de cliente**, además de arquitectura, bloqueos/dependencias, Ruff/formato, tipos/build, Django check y colección de estáticos. Se reprodujeron instalación vacía, segunda aplicación sin cambios, reversión completa y reaplicación en una base efímera eliminada al terminar. No se repitió la suite PostgreSQL completa de todos los módulos. Los casos sin base dirigidos también pertenecen al flujo general y no se deben sumar como pruebas distintas.

Registros privados: `.cache/sp03-t09/final2.xml`, `.cache/sp03-t09/migraciones.json` y `.cache/comprobaciones/20261112T040500Z-e4aec870/informe.json`. Las marcas UTC son del 12 de noviembre; la fecha local del cliente sigue siendo el 11. Solo se usaron datos sintéticos, sin SMTP externo o resultados del piloto.
