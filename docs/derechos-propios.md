# Derechos y contextos propios

SP03-T08 implementa **API011: GET /api/v1/me/access/**. La ruta exige una sesión nativa válida de una cuenta activa; no necesita CSRF por ser una lectura. Está disponible durante restricciones del producto y conserva Cache-Control: no-store, correlación y errores JSON comunes. Las operaciones anónimas de registro y entrada siguen su integración independiente de T09.

La [decisión DA06 E03](decisiones/DA06-E03-consulta-derechos-propios.md) concreta la proyección conservando OpenAPI. No se añaden modelos, migraciones, dependencias o datos reales.

## Respuesta y significado

| Campo | Contenido |
| --- | --- |
| personal_verified | Respaldo personal actual de M03, separado de correo confirmado, afiliación y representación. |
| personal_capabilities | Códigos ordenados y sin duplicados de facultades personales intrínsecas y elegibilidad de gobierno en algún ámbito vigente. |
| organization_contexts | Organizaciones representadas actualmente, con organization_id, name, representation_id y capabilities. |
| restriction_summary | Descripciones seguras de contextos con restricciones activas, sin relatos o identidades de los expedientes. |

Una cuenta aún sin respaldo puede completar su perfil y consultar o solicitar revisión de sus propias medidas. Tener respaldo habilita las facultades personales previstas en M08, sin exigir completitud del perfil del lector para consultar la bolsa. Las condiciones pendientes, como el calendario de oportunidades o RF45/RF59, se comprueban en su rama y no cierran toda la consulta.

Representar una entidad verificada permite las funciones organizacionales correspondientes sin otorgar respaldo personal. Si la entidad pierde la verificación, el contexto propio puede permanecer con su lista de facultades vacía. Una representación revocada desaparece; una nueva representación válida de esa entidad utiliza su nuevo UUID. Las futuras representaciones solo figuran cuando su created_at ya se ha alcanzado. No se devuelven vínculos de otras personas.

La lista personal no revela los documentos, raíces, otorgantes o ámbitos completos de las concesiones. Un código de gobierno indica que alguna concesión y ámbito actual permiten ofrecer la función en la interfaz. El recurso concreto puede requerir otras comprobaciones. No se debe convertir esa lista plana en un permiso global, reutilizarla como prueba o confiar en una copia del navegador para autorizar una petición.

No se ofrecen globalmente contactos de perfiles ajenos, porque dependen del perfil concreto, su completitud y visibilidad. Tampoco se ofrecen las acciones sintéticas de desarrollo. moderation.review no se interpreta como autorización automática para aplicar un bloqueo: la operación específica mantiene sus condiciones de alcance y revisión.

## Fuentes y coordinación

`application/access_state.py` utiliza las interfaces propietarias:

- M01 bloquea la cuenta activa. La sesión se comprueba de nuevo bajo ese ancla para detectar cambios de contraseña o habilitación durante una espera.
- M03 aporta el respaldo actual y el grafo académico de las instituciones relevantes, bajo anclas institucionales y de ámbitos.
- M04 aporta organizaciones, verificación y representaciones propias; los expedientes se bloquean para releer su estado, sin proyectar su evidencia privada.
- M08 obtiene concesiones propias abiertas y el cierre de sus ancestros, incluida su procedencia actual. Bloquea únicamente las capacidades relevantes y relee las concesiones, sin volcar el catálogo completo o los permisos de otras personas.
- M07 aporta medidas y restricciones actuales bajo anclas de medida y restricción; no expone sus relatos. El parámetro lock es opcional y conserva la lectura anterior de otros casos.

El reloj se consulta después de las esperas para evaluar vigencias y restricciones. Se deniegan cadenas sin raíz expresamente confiada, futuras, caducadas, retiradas, cíclicas o con ámbitos que no se pueden acreditar con los hechos reunidos. Una cadena modificada fuera del cierre conocido se trata conservadoramente hasta la siguiente lectura. El servidor vuelve a evaluar cada operación posterior con sus hechos actuales.

La proyección pura está en `modules/access/projection.py`. Reutiliza authorize y un resumen de gobierno definido junto al catálogo de reglas de policies.py, en lugar de mantener una segunda matriz independiente de permisos. Los DTO y la selección de datos permanecen separados de HTTP.

## Configuración de servidor

Los siguientes valores quedan vacíos por defecto en `.env.example`:

```dotenv
ACCESS_TRUSTED_ROOT_IDS=
ACCESS_POLICY_REFERENCES={}
ACCESS_ALLOWED_AUDIT_TYPES=
```

El primer valor contiene UUID de **concesiones raíz** acreditadas, no cuentas o nombres de roles. Para recuperar cuentas se usan exclusivamente las raíces de RECOVERY_TRUSTED_ROOT_IDS y el procedimiento de RECOVERY_PROCEDURE. Sus UUID no habilitan otras capacidades; una raíz de recuperación puesta solo en ACCESS_TRUSTED_ROOT_IDS tampoco se presenta como habilitada en T06.

ACCESS_POLICY_REFERENCES es un objeto JSON de identificadores Condition conocidos a referencias no vacías de decisiones acreditadas. Debe permanecer vacío para una condición mientras falten su decisión o sus comprobaciones en la operación afectada. No es un mecanismo para aprobar políticas desde la interfaz ni para publicar endpoints todavía pendientes. La recuperación no se configura en este objeto. Se rechazan claves repetidas, condiciones desconocidas, valores mal tipados y referencias vacías.

ACCESS_ALLOWED_AUDIT_TYPES contiene códigos técnicos expresamente permitidos, separados por coma. Su ausencia impide ofrecer audit.read aun con una concesión vigente. El consumidor de auditoría deberá comprobar también el ámbito real y el tipo de cada evento. Los valores de configuración y sus referencias no se devuelven al cliente.

## Restricciones, contrato y errores

Las restricciones activas filtran únicamente su acción y contexto exactos. Las advertencias y medidas revocadas, futuras o vencidas no retiran facultades. Las frases de restriction_summary son constantes seguras de servidor; no copian notas, motivos, nombres de responsables o datos de denuncias. La consulta sigue disponible para orientar a la persona restringida.

La ruta no acepta parámetros query o cuerpo. Rechaza las propuestas de actor, organización, facultades o banderas administrativas. Modificar campos de una sesión o copiar una respuesta anterior no conserva una concesión retirada. POST no modifica derechos y responde mediante el manejo común de métodos no permitidos y CSRF.

OpenAPI limita a cien elementos las listas de contextos y facultades. Los códigos se deduplican; si los contextos actuales superan el contrato, se devuelve 503 sin una lista parcial que aparente estar completa. Es un límite de representación del contrato, no un límite de negocio impuesto al número de organizaciones. La configuración general inválida también devuelve un error 503 seguro. La ausencia de una política pendiente simplemente omite las facultades de su rama.

## Verificar

Las pruebas están en `backend/application/tests/test_access_state.py`, `test_access_state_postgresql.py`, `test_access_state_concurrency_postgresql.py` y `backend/api/tests/test_access_state_postgresql.py`. Incluyen sesión real, consulta sin efectos de negocio, contratos cerrados, revocación de representación y verificación, delegación, ámbitos cíclicos, confianza separada de recuperación, restricciones persistentes y errores sin datos privados.

Diez carreras sincronizadas observan pg_blocking_pids: retirada de respaldo personal, revocación de representación, retirada del respaldo organizacional, concesión y ancestro retirados, vencimiento de concesión durante espera, cuenta inactiva, ciclo académico introducido durante espera, vencimiento de medida y cambio del hash de sesión durante espera. No se usa SQLite para acreditar estas propiedades.

`scripts/probar.ps1 -Modo todas` con esas rutas ejecuta la comprobación aislada. `scripts/comprobar.ps1` ejecuta el flujo general sin PostgreSQL. La evidencia final y sus límites se conservan en [derechos-propios.json](evidencias/derechos-propios.json). La conexión con la interfaz corresponde a T10; el siguiente entregable es T09, protección compartida de las entradas de identidad según su plan.
