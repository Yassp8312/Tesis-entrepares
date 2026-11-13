# Recorridos de cuenta conectados

SP03-T10. Fecha del cliente: 12 de noviembre de 2026. WI07/WI10, DV06, M01, RNF02/03/04; aporte parcial a AT02/AT16. Se mantienen Vue/TypeScript, Django/DRF y PostgreSQL, el origen común y los contratos históricos. Véanse [DA06 E05](decisiones/DA06-E05-integracion-identidad.md) y la [evidencia de ejecución](evidencias/recorridos-cuenta.json).

## Disponibilidad y recorridos

Las seis pantallas de T01 se conectan a las variantes de API protegidas de T09. La navegación ofrece entrada, creación y consulta propia de cuenta, conservando tipografía, colores, recursos locales, foco y pie del proyecto. La portada no presenta las funciones futuras de comunidad/publicación como disponibles.

| Pantalla | Acción explícita y resultado requerido |
| --- | --- |
| `/registro` | API002: correo/contraseña; Message válido y HTTP 202 |
| `/entrar` | API003: correo/contraseña; SessionState válido y HTTP 200 |
| `/confirmar-correo` | API007: token del fragmento; EmailConfirmationResult válido y HTTP 200 |
| `/recuperar-acceso` | API008: correo; Message válido y HTTP 202 |
| `/restablecer-contrasena`, alias `/nueva-contrasena` | API009: token/contraseña nueva; HTTP 204 sin datos |
| `/recuperacion-sin-correo` | API010: correo alegado/contacto privado/explicación; Message válido y HTTP 202 |
| `/mi-cuenta` | API005 y API011: cuenta propia y derechos actuales; permite solicitar confirmación API006 y salir por API004 |

El alias de contraseña admite la ruta que los correos de T05 ya emiten. No se reescriben las fuentes DSRM, los enlaces del servidor o sus firmas. Abrir una pantalla nunca consume el enlace: confirmación y contraseña necesitan el envío explícito del formulario. La repetición de contraseña es local y no se envía; los secretos conservan sus caracteres exactos. El campo interno `flow` y propiedades adicionales tampoco pasan al JSON de la operación.

El formulario manual permite registrar una alegación. El servidor comprueba el procedimiento y la autoridad al revisar el expediente. La recepción de la alegación no declara habilitada su revisión ni identifica un revisor. La configuración se comprueba en las operaciones de revisión; un 202 de recepción no acredita disponibilidad del encargado o aprobación. Registro y correo también conservan sus requisitos de origen, firmante y configuración del despliegue. Este incremento no modifica el `.env` privado, configura SMTP o concede respaldos académicos.

## Transporte y respuestas

`api/client.ts` incorpora `requestResult()`, que conserva estado HTTP y datos desconocidos; `request()` mantiene su comportamiento anterior. Continúan la correlación validada, `same-origin`, cookies de servidor, `no-store`, destinos relativos, CSRF en memoria y ausencia de reintentos automáticos de mutaciones.

`features/identity/service.ts` valida las formas cerradas y límites de Message, SessionState, AccountSelf, AccessState/OrganizationContext y EmailConfirmationResult. No acepta un 201 en lugar del 202 esperado o un objeto cualquiera con HTTP 200 como confirmación. `email_confirmed` del resultado de confirmación debe ser `true`. Las respuestas inesperadas no producen estados de éxito, concesiones o datos privados visibles.

El coordinador de cada pantalla distingue envío, acuse aceptado, éxito, error corregible y enlace no disponible. Registro y solicitudes conservan acuses condicionales, sin prometer nueva cuenta, entrega de correo, revisión favorable o acceso. El conflicto de un enlace no se describe como caducidad demostrada. Los fallos de red/plazo advierten que el resultado puede ser incierto y no repiten la solicitud. La validación local, etiquetas, ayudas, estado ocupado y foco de T01 se conservan.

## Sesión y datos privados

`createIdentitySession()` ofrece estado en memoria por instancia de aplicación mediante provide/inject; no introduce un almacén persistente o dependencia nueva. Consulta cuenta y, después, derechos propios. Una indisponibilidad de derechos conserva la cuenta autenticada con un aviso y sin capacidades inventadas. Las representaciones y sus nombres provienen de la API; representar una organización no se convierte en respaldo personal. La vista evita mostrar códigos internos como si fueran opciones ya implementadas.

Login y logout se serializan en esa instancia. Login descarta las proyecciones anteriores antes de comprobar otras credenciales y aplica el CSRF renovado solo después de validar SessionState. Cada lectura tiene una generación: respuestas anteriores a logout, invalidación o cambio de identidad no repueblan cuenta, derechos o contextos. Una respuesta de login invalidada tampoco instala su identidad o token CSRF.

Al iniciar la salida se retiran inmediatamente las proyecciones privadas, enlaces guardados y caché CSRF, y se renueva la clave de los formularios para descartar sus valores. El cierre solo se presenta como confirmado después del 204 contractual. Si falla, los datos siguen retirados y se permite comprobar la sesión o reintentar el cierre expresamente. Perder una respuesta no demuestra que el servidor haya cancelado su transacción. Descartar referencias JavaScript no acredita borrado seguro de la RAM del navegador.

Confirmar un token no copia sus banderas a la cuenta abierta: podría corresponder a otra persona. Se consulta nuevamente la cuenta propia. Tras cambiar contraseña se invalida la copia de sesión y se vuelve a consultar; no se inventa una entrada automática ni se afirma que una sesión de otra cuenta haya desaparecido. Las operaciones del servidor siguen revalidando permisos por actor, contexto, acción y recurso.

Al abandonar el documento se invalida la memoria de identidad; al restaurarlo desde historial persistido o recuperar el foco se consulta nuevamente el estado. Esto no es comunicación instantánea entre pestañas ni reemplaza la autorización del servidor. Las pruebas no acreditan todos los comportamientos de caché de todos los navegadores.

## Enlaces privados

`private-links.ts` captura exclusivamente el fragmento `token` de las dos finalidades. Antes de crear el historial HTML5 o iniciar consultas de sesión, reemplaza la dirección por su ruta limpia y conserva la referencia en un cierre de memoria. El guard del router hace lo mismo para navegación interna antes de publicar la nueva ruta, forzando el reemplazo aunque coincida con la ruta limpia anterior. Un enlace nuevo reinicia el formulario; las respuestas pendientes del anterior no se presentan como éxito del nuevo. Se cubren alias, mayúsculas y barra final admitidos por el router; el ancla `#contenido` conserva su función de accesibilidad.

No se acepta el token desde query, claves duplicadas, parámetros extra, valores vacíos/de control o de más de 4096 caracteres. Si no puede retirarse la dirección inicial, se descarta el token para envío. Los tokens no se introducen en props, campos ocultos, DOM, títulos, rutas de API o almacenamiento web. Se descartan al salir de su finalidad, al completarse/invalidarse el enlace y durante la limpieza de sesión. Recargar la ruta ya limpia pierde el enlace y exige abrirlo de nuevo desde el correo. No se valida una firma o una fecha de vencimiento en el navegador: decide el servidor.

## Comprobar la integración

La suite habitual se mantiene reproducible con Node y las dependencias fijadas:

```powershell
cd frontend
npm test
npm run typecheck
npm run build
```

Además, `backend/api/tests/test_identity_frontend_postgresql.py` inicia el servidor HTTP de pytest y ejecuta `frontend/tests/integration/identity-live.ts`. Utiliza el cliente, servicio, sesión y coordinadores de producción contra CSRF, cookies y PostgreSQL reales. Los tokens y contraseñas sintéticos llegan al proceso por stdin; sus salidas solo incluyen etapa, tipo de error o recuentos. La prueba siempre ejecuta ese recorrido HTTP, sin necesitar un navegador o el build.

Para ejecutar esa prueba con el entorno privado preparado:

```powershell
.\scripts\probar.ps1 integracion -q backend/api/tests/test_identity_frontend_postgresql.py
```

La revisión opcional de navegador añade `identity-browser.mjs` al mismo ensayo si se declaran `ENTREPARES_PLAYWRIGHT_PACKAGE` —ruta al `index.mjs` de una instalación de Playwright— y `ENTREPARES_CHROMIUM_EXECUTABLE` —ejecutable Chrome compatible—. Primero requiere compilar y ejecutar `scripts/preparar-web.ps1`. No descarga herramientas, añade dependencias a los locks o utiliza el perfil de navegación del usuario. El entorno de la sesión proporcionó Playwright 1.62.1 y Chrome 157.0.8103.39. El servidor de prueba ofrece los estáticos compilados con StaticFilesHandler; la entrega WSGI de producción conserva su configuración.

La revisión bloquea solicitudes externas, usa cuentas/contraseñas ficticias y no envía SMTP. Cubre los seis formularios, foco en el primer dato inválido, rechazo de acceso, consumo explícito sin token en URL/DOM, cambio de contraseña, cuenta/derechos, cambio de titular, solicitud de confirmación, recuperación, menú móvil y cierre confirmado con recarga. Comprueba almacenamiento web vacío y ausencia de excepciones JavaScript no controladas. Las respuestas HTTP de denegación previstas no se presentan como ausencia total de mensajes de consola.

Las capturas y el informe están en `.cache/sp03-t10/browser`, fuera de Git. Se contrastan cuenta a 1280/320 y registro a 390/320, sin desbordamiento horizontal observado. La vista se inspecciona visualmente a partir de esas capturas. No acredita lectores de pantalla, todos los dispositivos, conformidad WCAG completa, envío externo de correo o resultados del piloto. El control interactivo habitual del navegador no pudo inicializarse —error de recursos del entorno—; estas observaciones proceden del navegador automatizado aislado y de los ensayos HTTP, sin atribuirles acciones en pestañas del usuario.

Los recuentos definitivos, informes, huellas y conservación de datos se registran en la evidencia JSON y en [Seguimiento](seguimiento.md). **SP03-T11** comprobará integralmente identidad, expiración/doble consumo, límites y salida de correo de prueba, sin confundir el cierre de esta integración visual con el del sprint.
