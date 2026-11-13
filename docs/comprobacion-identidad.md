# Comprobación integral de identidad

**SP03-T11 · 13 de noviembre de 2026.** Se comprueban los recorridos implementados de cuenta, sesión, confirmación, restablecimiento y recuperación manual mediante las rutas publicadas del producto. Se incluyen la salida persistente y el comando de correo, con datos sintéticos y transporte en memoria. La evidencia técnica no constituye recepción externa de correo, revisión humana de identidad o resultado del piloto.

La fuente del criterio es el apartado de pruebas de `Contratos de API - Jorge Ricardo Cintra Rad.docx`: CT01 exige comprobar cookie, token CSRF, origen, entrada y token anterior a la rotación, junto con la ausencia de modificaciones indebidas. CT10 exige enlaces caducados, repetidos o de otra finalidad y control de las direcciones y decisiones de recuperación. VD04 del modelo lógico añade consumo único, finalidad y dominio reconocido. Las fuentes históricas mantienen su versión; [el registro de ejecución](evidencias/comprobacion-identidad.json) identifica también estas fuentes complementarias y sus huellas.

## Recorridos y criterios

`backend/api/tests/test_identity_acceptance_postgresql.py` ejecuta los nuevos escenarios contra `config.urls`, sin habilitar vistas de prueba ni sustituir permisos. Usa `Client(enforce_csrf_checks=True)`, PostgreSQL real y el comando `deliver_outbox`. Los enlaces de estos escenarios se extraen de los correos que prepara la cola; no se fabrican para saltar el recorrido.

| Criterio | Comprobación principal | Resultado que se exige |
| --- | --- | --- |
| CT01 · sesión y rotación | Registro, correo, consumo, entrada, token CSRF anterior y salida | El registro/consumo no autentica; el token anterior no cambia la sesión; la salida válida la elimina |
| CT01 · rechazo previo | Ocho mutaciones por cuatro variantes: sin cookie, sin cabecera, token incorrecto y origen ajeno | 32 rechazos CSRF, sin cambios de negocio ni cargos en el limitador |
| CT10 y VD04 · finalidad y vigencia | Confirmación y reset caducados o repetidos; intercambio de finalidad | Rechazo y conservación de cuenta, comprobaciones, respaldos, auditoría y salida |
| CT10, VD04 y AT08 · destinatario y respaldo | Consumo con otra sesión abierta; dominio reconocido/no reconocido y procedimiento presente/ausente | Solo se confirma la cuenta vinculada; el respaldo exige dominio exacto y procedimiento; no se transfiere a la sesión abierta |
| CT10 · recuperación manual | Alegación, revisión autorizada, nueva dirección, correo, consumo y entrada explícita | El encargado conserva su propia sesión y no recibe credenciales; la dirección anterior no conserva el acceso |
| CT10 · límites | Agotar solicitudes de reset y utilizar después el enlace emitido | 429 con Retry-After, sin nueva intención o invalidación indebida del enlace |
| CT10 · cola vigente | Comprobación caducada, invalidada o con dirección cambiada antes de preparar el correo | Se cancela la intención y no se envía o redirige a una dirección distinta |
| AT07 · atomicidad | Fallo después de una escritura de registro, confirmación, reset o aprobación manual | Se revierten los propietarios de negocio implicados; no se oculta el cargo técnico duradero |
| AT18 · secretos | Valores privados locales contrastados con archivos versionables y build | Informe sin valores privados y sin coincidencias de las representaciones comprobadas |

La regresión ampliada ejecuta las pruebas PostgreSQL de `backend/api/tests` y `backend/application/tests`: identidad, sesiones, raíces y concesiones, derechos actuales, restricciones, vistas, límites compartidos y trabajador de salida. Conserva también el recorrido TypeScript de T10 contra HTTP Django real. La matriz del registro enlaza criterios, casos ejecutados y resultados; no suma como pruebas distintas las repeticiones de un ensayo ni cada aserción de un caso.

## Correo y separación de responsabilidades

El registro crea una cuenta y una comprobación; el perfil y su completitud tienen su recorrido posterior. M09 conserva una intención pendiente con identificadores mínimos. El comando valida firma y origen, reclama, prepara y llama al transporte después del commit. Se usa únicamente `django.core.mail.backends.locmem.EmailBackend`; no se configura o utiliza SMTP externo.

Se comprueban los destinatarios, rutas y fragmentos de los mensajes, las filas sent/accepted y el consumo de sus enlaces por API. El token utilizable no queda en payloads, intentos o auditoría. Los contadores que imprime el comando tampoco incluyen correos, firmas o contraseñas. El correo en memoria prueba la preparación y aceptación por ese transporte de prueba; no acredita buzón, lectura, entregabilidad o idempotencia SMTP.

La batería existente del trabajador aporta carreras entre ejecutores, recuperación de reclamaciones y tratamiento de incertidumbre. Una aceptación del canal y el registro de su resultado no son una transacción distribuida. Los fallos inciertos conservan su tratamiento operativo; no se presentan como entrega exactamente una vez.

## Atomicidad y admisión

Los escenarios inyectan un fallo después de escribir una intención de registro o la evidencia de consumo/decisión. Se comparan cuenta, perfil, comprobaciones, expediente, respaldos, concesiones, salida, intentos, auditoría y sesiones antes/después. El error público sigue siendo el contrato común, sin el texto privado de la excepción.

`IdentityRateBucket` es infraestructura de admisión separada del caso de negocio. Un intento que supera CSRF, permisos y validaciones consume sus fases aunque después falle el caso; no debe revertirse junto con un login incorrecto o un error de auditoría. Por eso se contrasta aparte: persiste ante el fallo inyectado, mientras los propietarios de negocio se revierten. Un rechazo CSRF ocurre antes de la admisión y no cambia tampoco estos contadores. Esta distinción no amplía los permisos de una cuenta ni sustituye las comprobaciones del servidor.

## Hallazgos y correcciones

**Nuevo correo de recuperación.** La presentación de T01 conservaba un contacto genérico de hasta 1000 caracteres. La concreción DR-SP03-T06-01 ya adoptada requiere un nuevo correo cuyo control se compruebe durante la revisión; el adaptador vigente acepta email de hasta 254. El formulario, ayuda y validación local se ajustan a ello, conservando la clave `reply_contact` y la validación definitiva en servidor. Se comprueban formato, límite y envío de datos exactos. Aportar esa dirección no acredita su control por sí solo.

**Recepción y revisión son operaciones distintas.** La alegación puede registrarse sin que la revisión esté configurada. Su 202 no declara disponible un encargado ni autoriza cambiar la cuenta. Las operaciones de revisión exigen procedimiento y autoridad vigentes; la ausencia del procedimiento produce 503 allí. Ser staff o superusuario técnico tampoco sustituye una concesión confiada. Se precisa la guía de integración para reflejar esa diferencia, sin bloquear toda la identidad por una condición de una operación.

**Expectativas de prueba.** El primer ensayo nuevo esperaba un perfil al registrar y una contraseña marcada como inutilizable al aprobar la recuperación. Se corrigieron esas expectativas frente al código y el procedimiento ya documentados: el perfil se completa después; la aprobación deriva una credencial aleatoria no entregada, sustituye la dirección y deja inválida la contraseña anterior. El encargado recibe el expediente, no esa credencial ni una sesión del destinatario. No se cambia la lógica de producción para acomodar una expectativa de prueba.

**Presentación académica.** Se aplica la nueva instrucción del promotor: aplicación y entregables del repositorio sin promociones personales. Se actualizan las instrucciones locales, el pie y la maqueta de componentes. Las copias documentales distribuidas se depuran y las evidencias históricas afectadas identifican la edición de consulta; conservan sus dictámenes y las huellas de los artefactos en sus commits originales. Las fuentes históricas de diseño no se reescriben como si hubieran contenido esta nueva decisión.

## Reproducción

Con el entorno privado preparado, desde la raíz:

```powershell
.\scripts\probar.ps1 integracion -q backend/api/tests/test_identity_acceptance_postgresql.py
.\scripts\probar.ps1 integracion -q backend/api/tests backend/application/tests
.\scripts\comprobar.ps1
```

La protección de pytest exige PostgreSQL 17, cluster privado, rol de prueba y la base efímera `test_entrepares`. Los datos de desarrollo no son la base de estos ensayos. Se utilizan casos identificados como sintéticos y procedimientos de prueba explícitos; no se inventa una aprobación universitaria.

La comprobación de secretos necesita el entorno privado real y un build ya preparado:

```powershell
.\.tools\uv\0.13.6\uv.exe run --locked --env-file .env python scripts/verificar_privacidad.py --output .cache/sp03-t11/privacidad.json
```

El control contrasta las claves y contraseñas configuradas de Django, base, correo, límites y firma, en texto, escape JSON, porcentaje URL y base64. Solo publica recuentos y nombres de archivos con coincidencias, nunca los valores. Su alcance es esos valores y representaciones; no demuestra ausencia de otros secretos, codificaciones o datos personales desconocidos.

La revisión opcional de navegador de T10 puede repetirse con Playwright/Chrome disponibles en el entorno, después del build. `ENTREPARES_PLAYWRIGHT_PACKAGE` identifica el módulo instalado, `ENTREPARES_CHROMIUM_EXECUTABLE` el ejecutable y `ENTREPARES_BROWSER_OUTPUT` permite guardar los resultados en un directorio bajo `.cache`; esta tarea utiliza `.cache/sp03-t11/browser` para conservar los de T10. Los informes identifican versiones y recorrido concretos. No utiliza el perfil del usuario o datos de participantes.

## Alcance del resultado

La regresión PostgreSQL de API y aplicación pasó **555 casos**, incluidos los **24 nuevos** de aceptación. El flujo general pasó **794 casos del servidor sin PostgreSQL y 152 del cliente**. La repetición del caso HTTP con navegador pasó con 15 aspectos revisados, seis capturas y cuatro medidas sin desbordamiento horizontal; es una repetición del mismo caso y no se suma como otro caso distinto. Se inspeccionaron las composiciones de escritorio y móvil. El control de valores privados configurados y el de referencias personales retiradas no encontraron coincidencias en los archivos versionables y el build actual.

Los JUnit, correspondencia de casos, comprobación de secretos, huellas y estado de desarrollo quedan en el registro JSON y en [Seguimiento](seguimiento.md). CT01, CT10 y VD04 se valoran en el alcance de identidad implementado; CT11 recibe evidencia técnica del trabajador y mantiene sus límites de aceptación externa. La accesibilidad completa, carga nacional, recepción real del correo, procedimientos humanos y piloto requieren sus propias comprobaciones.

SP03 permanece abierto. El siguiente trabajo, **SP03-T12**, es el ensayo interno de publicación y revocación tempranas con M04/M05/M08 y datos sintéticos, sin añadir endpoints o declararlo publicación funcional del producto.
