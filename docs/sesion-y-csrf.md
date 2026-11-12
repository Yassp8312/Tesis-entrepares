# Sesión, CSRF y consulta de identidad propia

Actualización SP03-T10: los [recorridos de cuenta](recorridos-cuenta.md) ya conectan las pantallas con API real, sesión nativa, renovación CSRF y limpieza de datos privados. La vista previa conserva sus datos simulados; los resultados históricos del incremento original permanecen identificados más abajo.

Actualización SP03-T09: se publican las variantes de API con permisos explícitos y [límites compartidos de identidad](limites-identidad.md). Las bases de los adaptadores conservan la denegación predeterminada; las condiciones de cada caso siguen vigentes. La conexión de las pantallas reales continúa en T10. Los resultados y estados descritos más abajo conservan su carácter histórico del incremento original.

**SP03-T03 · 10 de noviembre de 2026.** Se implementan los casos y adaptadores de API001, API003, API004 y API005 con Django 5.2 y sesiones de servidor. Se conservan el origen común, las cookies, los errores JSON y los diez propietarios del monolito.

## Operaciones y publicación

| Contrato | Ruta y método | Estado del incremento |
| --- | --- | --- |
| API001 | `GET /api/v1/auth/csrf/` | Publicada; entrega comprobación enmascarada y cookie CSRF, sin iniciar sesión |
| API003 | `POST /api/v1/auth/login/` | Caso y adaptador implementados; acceso anónimo solo en URLConf de pruebas hasta configurar límites SP03-T09 |
| API004 | `POST /api/v1/auth/logout/` | Publicada; requiere CSRF válido incluso sin sesión y descarta únicamente la sesión actual |
| API005 | `GET /api/v1/me/` | Publicada; exige una sesión autenticada y cuenta técnicamente activa |

Registro y entrada permanecen fuera del URLConf de producción: no se introduce una ruta anónima de credenciales sin los límites compartidos acordados. El cierre de T03 corresponde a la implementación y comprobación de sus casos; no declara API003 abierta al público ni conecta las pantallas de T01. Esa integración corresponde a T10.

## Arranque y rotación CSRF

`CsrfBootstrapView` usa `get_token` de Django. Devuelve un objeto cerrado `csrf_token` con el token enmascarado; la cookie contiene el secreto gestionado por el servidor. No asigna sesión, cuenta o facultades. Consultarlo otra vez produce otra máscara del mismo secreto, conservando válidos los tokens anteriores hasta que se rote ese secreto.

La comprobación de origen valida siempre el host permitido. Rechaza un `Origin` ajeno, `null`, diferencias de esquema y metadatos de navegación entre sitios u orígenes. Las llamadas del navegador de igual origen y la navegación directa son admisibles. Cuando no existen esos encabezados, se admite el cliente directo sin asumir que haya autenticación; un token CSRF no constituye una sesión. No se añaden cabeceras CORS para compartir el resultado con otros orígenes.

Después de autenticar, Django rota el secreto CSRF. La respuesta `SessionState` contiene un token enmascarado del secreto renovado, distinto del anterior. El token previo se rechaza sin cambiar identidad, sesiones, auditoría o cookies. El cliente común deberá aplicar `setCsrfToken` con la respuesta validada al conectar el recorrido en T10; después de salir deberá descartar su caché y estado privado. No se usan JWT o almacenamiento web de credenciales.

## Autenticación y sesión de servidor

`application/identity/sessions.py` coordina los hechos de M01 y M03, la auditoría M10 y un protocolo `SessionGateway`. No recibe modelos ORM o tipos HTTP. `config/session_gateway.py` implementa el puente con `django.contrib.auth`: mantiene los usuarios ORM dentro de la infraestructura y entrega al coordinador referencias UUID.

La entrada acepta únicamente correo y contraseña. Conserva exactamente la contraseña y usa los límites y tipos de `LoginInput`; no aplica los validadores de una contraseña nueva a un secreto ya existente. El backend de Django verifica el hash, realiza su trabajo de endurecimiento para una cuenta inexistente y comprueba la habilitación técnica. La actualización automática de un hash antiguo y `last_login` también quedan dentro de la transacción. Un acceso denegado no conserva una actualización parcial del hash.

M01 bloquea primero la cuenta por la misma identidad `LOWER(email)` utilizada por autenticación y unicidad. La autenticación se realiza después de esa posible espera, para leer la contraseña y habilitación confirmadas por la transacción anterior. Una cuenta ausente, deshabilitada o una contraseña incorrecta producen el mismo error público `FORBIDDEN`, sin explicar cuál de esas situaciones ocurrió.

El puente usa `login` nativo de Django y fuerza también un identificador de sesión nuevo cuando la misma persona vuelve a entrar. La sesión anterior desaparece. Se conservan las preferencias de una sesión anónima según el comportamiento nativo; al cambiar de cuenta se vacía la sesión previa para no trasladar datos privados entre personas. La respuesta JSON no contiene identificador de sesión, hash, secreto de cookie, capacidades o banderas de administración. La cookie de sesión mantiene HttpOnly, SameSite y Secure conforme a los ajustes del entorno.

Un bloqueo del producto no se interpreta como deshabilitación técnica ni impide entrar, consultar la identidad propia o salir. Esas operaciones permiten conocer la situación y acceder a sus vías de revisión. No conceden permiso para las acciones afectadas por una medida. Ser superusuario técnico tampoco genera respaldo institucional o concesiones de M08.

## Commit conjunto y errores

El guardado de sesión de Django ocurre normalmente en `SessionMiddleware.process_response`, después de la vista. Limitar una transacción al caso de aplicación dejaría ese guardado fuera de la auditoría. `config/session_transactions.AtomicSessionMiddleware` extiende el middleware nativo y rodea el ciclo de los **POST de vistas marcadas como mutaciones de sesión**, incluido su guardado final, con una transacción del mismo PostgreSQL.

La selección utiliza la clase resuelta de la vista y un atributo del servidor; una ruta inexistente, un GET o un dato del cuerpo no activan ese límite. La integración nativa y el adaptador comprueban la marca interna. Si falta el middleware o el motor de sesiones no es el de base de datos previsto, la operación falla cerrada. No se pretende garantizar atomicidad entre bases diferentes o motores de caché.

Un error de la vista, de auditoría, del guardado o del vaciado de sesión revierte los cambios de la transacción y descarta las cookies de sesión/CSRF producidas por la operación fallida. Se conserva la sesión anterior cuando la había. Los errores del middleware se normalizan sin imprimir parámetros privados del guardado de sesión. Los eventos de entrada/salida contienen actor, recurso de cuenta y correlación, nunca la clave de la sesión, contraseña o token.

Una excepción en el commit requiere distinguir el resultado de su acuse. Si el servidor ya confirmó antes de perderse la respuesta, ese commit no puede deshacerse por declarar un error. El adaptador devuelve un error y no revela las cookies nuevas; puede quedar una sesión huérfana de servidor que sigue su caducidad normal. Las pruebas cubren ambos casos y no presentan la pérdida de acuse como rollback garantizado o ejecución exactamente una vez.

## Consulta propia y estados independientes

`AccountSelf` contiene exactamente `id`, `email`, `email_confirmed` y `personal_verified`. La cuenta procede de la sesión verificada de Django, no de un UUID, correo o contexto organizacional enviados por el cliente. El coordinador vuelve a leer y bloquear su habilitación y obtiene las proyecciones propietarias actuales.

La confirmación del correo requiere una comprobación de finalidad `email_confirmation`, consumida durante su intervalo válido, sin invalidación, para la dirección de acceso actual y con un instante de consumo no futuro. Los marcadores `sample-only`, un restablecimiento de contraseña o una dirección anterior no sirven como confirmación. Que el enlace caduque después de consumirse correctamente no borra esa confirmación histórica. Esta lectura de metadatos no sustituye la firma y el consumo seguro que implementará T04.

La verificación personal procede de la vista propietaria de M03 y permanece separada: puede existir un respaldo manual aprobado sin correo confirmado, y una confirmación no concede respaldo por sí sola. Una retirada se refleja en la consulta siguiente. La representación organizacional, los méritos declarados y los privilegios técnicos no se convierten en esos hechos.

Salir elimina solo la sesión actual; no borra cuenta, perfil o respaldo ni afecta a otra sesión de la persona. `GET /auth/logout/` devuelve método no permitido y conserva una sesión válida. Un POST sin sesión sigue siendo utilizable con CSRF válido. El puente recupera la identidad nativa desde la sesión al auditar la salida: no confunde con una identidad autenticada la caché anónima que DRF puede asignar en una vista sin autenticadores.

## Comprobaciones

```powershell
.\scripts\probar.ps1 -Modo todas backend/api/tests/test_sessions.py backend/api/tests/test_sessions_postgresql.py -q
.\scripts\comprobar.ps1 -ConPostgreSQL
```

Las **73 pruebas nuevas —22 sin base y 51 PostgreSQL—** comprueban origen/host, máscaras y cookies, contrato cerrado, entrada, rotación incluso al repetir usuario, cambio de cuenta, errores uniformes, CSRF ausente/incorrecto/ajeno/anterior, GET sin cierre, salida de una sola sesión y salida anónima.

También cubren revocación por cambio de contraseña, proyección propia sin suplantación por parámetros o encabezados, las combinaciones de confirmación/respaldo, retirada actual, bloqueo del producto y superusuario técnico. Dos carreras observan esperas reales con conexiones distintas: una contraseña o habilitación modificada antes de adquirir el ancla se relee antes de autenticar. Los ensayos de fallo incluyen auditoría antes/después de escribir, guardado final, vaciado de sesión, rehash automático y pérdida de acuse del commit, con sanitización y conservación de cookies cuando corresponde.

La regresión general pasó **1707 pruebas del servidor —551 sin base y 1156 PostgreSQL— y 91 del cliente**, sin fallos u omisiones, además de arquitectura, dependencias/bloqueos, Ruff/formato, tipos/build, Django check, collectstatic y correspondencia de migraciones. El chequeo actual de desarrollo y `migrate --check` también pasaron. Desarrollo conserva su esquema y cero filas en las 37 tablas de negocio; la base efímera se eliminó.

Los resultados y huellas se recogen en [sesion-y-csrf.json](evidencias/sesion-y-csrf.json). Las pruebas usan identidades y contactos ficticios, sesiones reales de Django y la base efímera protegida; no son resultados del piloto. No se añaden modelos, migraciones o dependencias. La activación anónima de entrada, sus límites distribuidos y la limpieza de estado visual conservan sus tareas T09/T10.

Trazabilidad: **WI07; API001/003/004/005; RF02/06/56; CU02/CU11/CU12; RNF02/RNF04; AT02/CT01**. Se aporta evidencia de sesión y CSRF, sin declarar todos los requisitos de seguridad o el WI completo terminados.

Siguiente: **SP03-T04 · Confirmar correo de forma atómica**, con firma, finalidad, vencimiento, consumo único y coordinación del respaldo cuando proceda.

Actualización SP03-T04: la [confirmación de correo](confirmacion-correo.md) está implementada y probada por separado de la sesión; consumir un enlace no inicia sesión ni sustituye la cuenta abierta. La habilitación de sus adaptadores mantiene las condiciones T09/T10. Esta guía conserva los resultados históricos de T03.
