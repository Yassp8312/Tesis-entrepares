# Autoridad inicial protegida

SP03-T07 implementa SYS03 mediante `bootstrap_authority`, con propietarios M01/M03/M08/M10 y aporte a WI01/WI08/WI09, AT01/AT06/AT18 y RNF01/03/06/14. La [decisión DA06 E02](decisiones/DA06-E02-autoridad-inicial.md) establece sus límites técnicos. No hay endpoint de incorporación inicial.

## Preparar una designación acreditada

La persona responsable del despliegue debe identificar al operador que ejecutará el comando, al destinatario, la capacidad concreta, el ámbito y el intervalo autorizados. Debe existir una aprobación documentada del procedimiento y una evidencia de respaldo, identificadas por UUID. Sus documentos y las versiones del registro se conservan en un archivo privado accesible exclusivamente a responsables autorizados. El comando no certifica la veracidad de esos documentos por recibir sus referencias.

Las cuentas operadora y destinataria ya deben existir y estar técnicamente activas. Pueden ser la misma cuenta si así se acredita expresamente la primera autoridad. La contraseña debe ser la del operador. Tener una cuenta, un correo institucional, una afiliación, is_staff o is_superuser no crea esta autorización. Tampoco se concede verificación personal al destinatario.

El registro es JSON UTF-8 sin claves repetidas, máximo 128 KiB y entre una y cien designaciones. Solo admite `schema: 1` y `authorizations`. Cada entrada exige exactamente estas claves. El ejemplo usa únicamente UUID ficticios; no representa personas o autorizaciones reales:

```json
{
  "schema": 1,
  "authorizations": [
    {
      "grant_id": "11111111-1111-4111-8111-111111111111",
      "operator_id": "22222222-2222-4222-8222-222222222222",
      "account_id": "33333333-3333-4333-8333-333333333333",
      "capability_code": "identity.recovery.review",
      "scope_kind": "global",
      "scope_id": null,
      "valid_from": "2026-11-11T00:00:00+00:00",
      "valid_until": "2026-12-11T00:00:00+00:00",
      "procedure_id": "44444444-4444-4444-8444-444444444444",
      "evidence_id": "55555555-5555-4555-8555-555555555555"
    }
  ]
}
```

Los UUID deben ser canónicos, no nulos ni cero. `grant_id` identifica de forma estable la designación; dos entradas del mismo registro tampoco pueden ocupar la misma combinación de destinatario/capacidad/ámbito. Las fechas requieren zona y un intervalo coherente. Se puede declarar `valid_until: null`; una ejecución solo aplica cuando `valid_from <= ahora < valid_until`, si hay fin. Repetir no extiende el intervalo.

El ámbito puede ser `global` con `scope_id: null`, o `academic` con el UUID de un ámbito M03 existente, de institución curada y con toda su ascendencia válida. No se admite ámbito organizacional en esta vía inicial. Las capacidades académicas o de auditoría pueden usar un ámbito académico; las demás de esta tabla exigen global:

| Capacidad | Alcance de la designación inicial |
| --- | --- |
| academics.scope.manage | Global o académico |
| academics.verification.review | Global o académico |
| academics.researcher.request | Global o académico |
| academics.researcher.award | Global o académico |
| audit.read | Global o académico |
| academics.domain.manage | Global |
| organizations.verification.review | Global |
| publications.highlight | Global |
| moderation.review | Global |
| identity.recovery.review | Global |

Estas concesiones no eliminan las condiciones pendientes de la acción: por ejemplo, protocolo de investigador, reglas de destacados, alcance de moderación o tipos permitidos de auditoría. El catálogo creado por el comando mantiene `is_delegable=false`; la gestión funcional de delegación se incorpora en SP05.

## Configurar y ejecutar

Guardar el registro revisado en una ruta absoluta privada fuera de Git. No añadir al repositorio datos de personas o documentos de respaldo. Las pruebas usan únicamente archivos temporales sintéticos. Configurar en el entorno del servidor:

```dotenv
INITIAL_AUTHORITY_MANIFEST=<ruta absoluta del registro privado revisado>
INITIAL_AUTHORITY_SHA256=<SHA256 hexadecimal en minúsculas de sus bytes exactos>
```

La huella se calcula sobre el archivo completo, antes de configurarlo; por ejemplo con `Get-FileHash -Algorithm SHA256 -LiteralPath <ruta>`. SHA256 comprueba que se cargan los bytes seleccionados; no sustituye la aprobación de quien controla el despliegue. Los dos valores vacíos deshabilitan el comando. No se acepta una ruta alternativa por argumentos y se rechaza un archivo que sea un enlace simbólico directo.

Desde una terminal protegida, con el entorno y PostgreSQL preparados:

```powershell
.\scripts\django.ps1 bootstrap_authority --authorization-id 11111111-1111-4111-8111-111111111111
```

Introducir la contraseña del operador cuando se solicite, sin escribirla en el comando o en el registro. Si Python no puede leerla sin eco, el comando termina sin aplicar la designación. No ofrece modo anónimo, parámetros para establecer privilegios ni un argumento de contraseña. La salida informa únicamente si se creó la designación o se comprobó una repetición, sin direcciones, credenciales o documentos.

Después de crear la concesión, configurar explícitamente las raíces de confianza que use cada consumidor. Para recuperación de cuentas, `RECOVERY_TRUSTED_ROOT_IDS` contiene el **grant_id** creado, y `RECOVERY_PROCEDURE` debe corresponder al procedimiento adoptado de T06. Crear una fila por sí solo no incorpora ese UUID a ningún conjunto de confianza. Las operaciones futuras de otros módulos reunirán sus hechos y condiciones en sus propias tareas.

## Repetición, concurrencia y evidencia

El comando usa la contraseña vigente del operador y relee habilitación, ámbito y vigencia después de esperar los bloqueos. Una actualización nativa de hash de contraseña obsoleto queda dentro de la misma transacción: si falla la auditoría, también se revierte. No se inicia sesión web o actualiza last_login. Las sesiones basadas en un hash anterior se someten a la comprobación nativa habitual de Django.

La coordinación bloquea las cuentas en orden UUID, institución y ámbitos ordenados cuando aplica, catálogo M08 y concesión. Los futuros escritores de estos datos deben respetar las mismas anclas. El catálogo se inserta mediante la unicidad nativa si dos operaciones intentan crearlo inicialmente; no se cambia una política existente para resolver un conflicto. Una concesión distinta que ocupe la posición, una raíz cerrada o un contenido distinto del registro causan conflicto.

M10 registra `access.bootstrap.create` o `access.bootstrap.replay` con el operador autenticado, concesión, ámbito, destinatario relacionado, referencia UUID de evidencia y huella de la entrada canónica. Los relatos, documentos, correos, contraseñas y archivo completo no se copian a auditoría. La procedencia permite contrastar la misma autorización al repetir, incluso si el registro se reformatea o se le añaden otras entradas independientes. Se deben conservar sus versiones aprobadas para interpretar las referencias históricas.

Errores de autenticación o configuración no se atribuyen como decisiones a una cuenta que no haya sido comprobada. Los mensajes de error del comando están acotados y no reflejan excepciones con parámetros privados. No se crean datos parciales por una operación fallida ni se confunde la salida positiva con una comprobación institucional ejecutada por el software.

## Comprobaciones

La suite específica es `backend/application/tests/test_bootstrap.py` y `test_bootstrap_postgresql.py`. Se contrasta también la proyección M10 y la recuperación de T06. Usar `scripts/probar.ps1 -Modo todas` con las rutas de esas pruebas y temporales nuevos dentro de `.cache`; este ejecutor fija los ajustes de prueba y verifica el cluster privado antes de usar `test_entrepares`.

La evidencia final se conserva en [autoridad-inicial.json](evidencias/autoridad-inicial.json). El incremento no cambia modelos, migraciones, dependencias o datos reales de desarrollo. El próximo trabajo es SP03-T08: consultar derechos propios mediante API011.
