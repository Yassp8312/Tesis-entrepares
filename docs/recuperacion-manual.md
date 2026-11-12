# Recuperación de acceso sin correo disponible

Actualización SP03-T09: se publican las variantes de API con permisos explícitos y [límites compartidos de identidad](limites-identidad.md). Las bases de los adaptadores conservan la denegación predeterminada; las condiciones de cada caso siguen vigentes. La conexión de las pantallas reales continúa en T10. Los resultados y estados descritos más abajo conservan su carácter histórico del incremento original.

SP03-T06 implementa API010, API095, API096 y API097 bajo la [decisión DR-SP03-T06-01](decisiones/DR-SP03-T06-01-recuperacion-manual.md), adoptada explícitamente por el promotor. RF07/RF56, CU12, RNF02/RNF04, WI07/WI13 y AP20/AT08/CT10 tienen un aporte parcial; no se acredita el piloto ni la ejecución de comprobaciones humanas reales.

## Recorrido y responsabilidades

El interesado aporta correo anterior, nuevo correo y explicación privada. Recibe un `message` uniforme con 202, sin ID de cuenta, expediente, token o sesión. M01 crea T03 pendiente y sin cuenta vinculada; M10 registra el hecho con actor/contexto `system`, sin copiar el relato o los correos. No se consulta la existencia de la cuenta para recibir la solicitud y no se envía correo en esta etapa.

Un encargado con la capacidad global vigente `identity.recovery.review` consulta la bandeja paginada o el expediente mínimo. El procedimiento exige revisión humana de identidad y del control de la nueva dirección antes de aprobar. El motivo privado registra los métodos y referencias mínimas. El sistema conserva quién decidió, cuándo y bajo qué versión del procedimiento; no presenta el relato como prueba automáticamente validada.

La aprobación coordina M01/M08/M09/M10 desde `application/identity/recovery.py`. M01 cambia la dirección, deriva una credencial aleatoria que no se entrega, invalida comprobaciones pendientes anteriores y crea una comprobación `password_reset` de 30 minutos mediante el propietario de T05. M09 registra una intención con payload `{challenge_id}` y destino privado; el ejecutor existente prepara el enlace en memoria después del commit. M10 audita la decisión mediante códigos y UUID, sin contraseña, token, hash, direcciones o relato. El rechazo registra la decisión sin cambiar la identidad ni enviar correo.

El encargado recibe solo `RecoveryRequest`. No obtiene contraseña, enlace utilizable o sesión del interesado. Las sesiones previas de la cuenta pierden validez por el hash nativo en su siguiente acceso; la sesión de otro encargado sigue siendo suya. El consumo del enlace usa T05, no inicia sesión y no concede verificación personal. Los respaldos y afiliaciones existentes se conservan. Las comprobaciones consumidas históricas no se reescriben; una confirmación de la dirección anterior no confirma la nueva.

## Autorización y concurrencia

Los selectores M08 aportan hechos de la capacidad concreta, sin deducir autoridad de `is_staff` o `is_superuser`. `RECOVERY_TRUSTED_ROOT_IDS` establece las raíces confiadas explícitas; se evalúan delegación, vigencia y ámbito mediante la política pura existente. M07 aporta solo restricciones actuales para que la operación no eluda una medida aplicable. Si falta concretar una condición de bloqueo aplicable, la operación sigue cerrada.

Antes de decidir se hace una prelectura autorizada sin bloqueos para reunir el identificador candidato. No es una autorización reutilizable. La transacción definitiva bloquea cuentas M01 en orden UUID, catálogo M08, concesiones ordenadas y expediente T03. Relee autoridad, estado, alegación y destino, y resuelve de nuevo el correo anterior. Una modificación concurrente produce conflicto. Esta separación conserva el orden incluso si el llamador ya tiene una transacción exterior; los futuros coordinadores no deben anteponer otros bloqueos.

El encargado no aprueba su propia recuperación. Un estado terminal no se reabre por repetir o invertir la decisión. Una dirección ocupada conserva la restricción nativa `uq_t01_01`: solo esa colisión se traduce a conflicto mediante savepoint. La derivación del hash puede consumir tiempo; la autoridad se comprueba también después de las escrituras y antes de confirmar. Un permiso vencido durante la operación causa rollback.

Los futuros escritores de capacidades deben respetar las mismas anclas de cuenta/catálogo/concesión; las lecturas de decisión bloquean el catálogo y las concesiones de esta capacidad global. Es una serialización conservadora apropiada para la bandeja pequeña del piloto, no una medición de escalabilidad nacional. La paginación usa orden estable por fecha/UUID, con páginas de 1 a 100; el conjunto puede cambiar entre peticiones.

## Configuración y publicación

Los valores de referencia están en `.env.example`. El procedimiento y las raíces quedan vacíos por defecto. No se modifican el entorno privado ni los siete originales DSRM al adoptar esta decisión. Las claves y el origen de correo son los del restablecimiento; el ejecutor configura además la plantilla de confirmación antes de procesar cualquier lote.

Los adaptadores permanecen fuera del URLConf público y con denegación predeterminada hasta T09. Las subclases habilitadas solo existen en las pruebas, que ejercitan CSRF nativo incluso para la solicitud anónima. Se rechazan campos extra, parámetros repetidos y destinos o identidades alternativos aportados a API097. La futura interfaz de T10 debe pedir una nueva dirección de correo, conservar la explicación privada y presentar el significado de la aprobación al encargado en su consola.

No se añaden tablas, migraciones o dependencias. La comprobación de identidad y el reto manual del correo quedan fuera del sistema en esta versión; las pruebas de software verifican la transición autorizada y la integridad, no la veracidad de una videollamada. El control operativo de la actuación de los encargados sigue siendo necesario. Los límites de abuso y la publicación segura se incorporan en T09, antes de exponer estos endpoints.

## Verificación reproducible

`scripts/probar.ps1` permite elegir los ajustes aislados; para la suite general sin base usar `scripts/comprobar.ps1`. Para integración dirigida, ejecutar pytest con `--ds=config.settings.test` y `-m 'postgresql or not postgresql'` sobre `backend/application/tests/test_recovery.py`, `test_recovery_postgresql.py` y `backend/api/tests/test_recovery_postgresql.py`, cargando únicamente la configuración del cluster privado. No ejecutar con los ajustes de desarrollo de `.env`: la protección del entorno rechaza ese destino antes de crear la base efímera.

La evidencia final y sus límites se registran en [recuperacion-manual.json](evidencias/recuperacion-manual.json).
