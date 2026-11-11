# DR-SP03-T06-01: recuperación sin acceso al correo

Fecha del cliente: 11 de noviembre de 2026. Tarea SP03-T06. Concreción de PB02/Q13 adoptada por Jorge como promotor del producto. No equivale a acreditación del MES, de una universidad o de un encargado real. Los originales DSRM y sus estados históricos se conservan.

## Decisión acordada

Jorge respondió «Sí, revisión por encargado autorizado» a la propuesta de que un administrador o encargado con permiso específico compruebe la identidad mediante revisión presencial o videollamada y evidencias verificables, dejando el motivo de su decisión. Respondió «Sí, nuevo correo comprobado y enlace» a comprobar además el control de una nueva dirección y enviar allí un enlace de un solo uso, sin entregar al encargado una contraseña o sesión del solicitante.

Se adopta un procedimiento de revisión humana. Aprobar significa atestiguar **ambas comprobaciones** sobre el expediente concreto. El servidor no puede acreditar por sí mismo lo ocurrido en una reunión ni convierte el texto aportado por el solicitante en evidencia validada. La habilitación de cada despliegue debe identificar encargados reales y conceder expresamente `identity.recovery.review`; las banderas de Django no bastan.

## Procedimiento del encargado

1. Abrir el expediente mediante la bandeja restringida y contrastar la identidad de quien reclama la cuenta asociada al correo anterior. Utilizar comprobaciones presenciales o por videollamada y fuentes verificables independientes del relato. Conocer un correo, un nombre o información pública de un perfil no basta.
2. Comprobar el control del **nuevo correo exacto** que figura en el expediente mediante un intercambio supervisado con esa dirección, por ejemplo un reto nuevo y una respuesta que demuestre su recepción. El intercambio manual se hace fuera de la plataforma en esta versión. No aceptar como prueba una mera dirección escrita o una captura aportada sin contrastar.
3. Registrar en el motivo el método de identificación, las referencias mínimas de la evidencia, la fecha de las comprobaciones y cómo se contrastó el nuevo correo. No incluir contraseñas, códigos del reto, documentos completos ni secretos. No adjuntar documentos de identidad al formulario.
4. Si no se comprueban ambas condiciones, rechazar con motivo. Si existe incertidumbre, mantener pendiente hasta aclararla. La aprobación es una declaración formal del encargado autenticado respecto de este expediente; no una aprobación automática por dominio.
5. Aprobar solo después de explicar al solicitante que se sustituirá el correo anterior y se invalidarán las credenciales y sesiones previas. El encargado no puede aprobar su propia recuperación: debe intervenir otro encargado autorizado.

## Concreciones de implementación

- `reply_contact` se concreta como la nueva dirección de correo: formato email, máximo 254 caracteres. Se conserva el nombre de campo contractual. Esto restringe el contacto genérico de hasta 1000 caracteres de la base histórica; no añade otro destino al cuerpo de la decisión. Los registros históricos que no contengan un correo válido no se pueden aprobar sin un nuevo expediente válido.
- La nueva dirección debe ser distinta de la anterior y no pertenecer a otra cuenta. No se fusionan identidades ni se sobrescribe otra cuenta.
- La solicitud anónima no resuelve ni vincula una cuenta y no envía enlaces. El acuse es uniforme para correos existentes o desconocidos. No informa públicamente del estado del expediente.
- API097 conserva exactamente `decision` y `reason`. La aprobación atestigua las comprobaciones anteriores respecto de la alegación y destino del expediente que se relee bajo bloqueo. No admite un UUID de cuenta, destino alternativo ni un booleano de «identidad verificada» aportados por el cliente HTTP.
- Una aprobación sustituye correo y credencial dentro de la misma transacción que el expediente, la comprobación de un solo uso, la intención de envío y la auditoría. El hash de una credencial aleatoria no entregada revoca la contraseña y sesiones previas; el interesado elige su contraseña mediante el flujo ya implementado en T05. No se inicia sesión y no se entrega esa credencial transitoria a nadie.
- El enlace vence a los 30 minutos y se consume una sola vez. La aprobación no certifica la entrega del correo. Ante un envío pendiente o fallido se conserva la intención recuperable de M09; la persona puede solicitar el restablecimiento ordinario en la nueva dirección si necesita un enlace nuevo.
- No se crean ni retiran respaldos académicos, méritos, representaciones o distinciones. El nuevo correo no adquiere una confirmación automática en T02 por la mera aprobación manual; el control del enlace y la confirmación de correo siguen siendo operaciones distintas.

## Activación y límites

`RECOVERY_PROCEDURE=DR-SP03-T06-01` declara que el despliegue aplica esta versión. `RECOVERY_TRUSTED_ROOT_IDS` contiene UUID de **concesiones raíz** realmente acreditadas, no cuentas. Se comprueban capacidad, ámbito global, cadena de delegación, procedencia y vigencia. Sin autoridad o procedimiento configurados, la revisión se deniega. No se crean concesiones a partir de esta decisión documental.

T06 prepara los adaptadores cerrados de API010 y API095–097. Su publicación con límites compartidos corresponde a T09; la conexión y los textos del formulario de nueva dirección, así como la advertencia de aprobación de la consola, corresponden a sus tareas de interfaz. No debe publicarse un botón de aprobación que omita explicar que atestigua las dos comprobaciones. No hay envío real a usuarios, procedimiento institucional ejecutado o resultados de piloto acreditados en esta tarea.
