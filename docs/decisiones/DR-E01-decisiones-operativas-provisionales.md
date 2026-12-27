# DR-E01: decisiones operativas provisionales

Fecha: 27 de diciembre de 2026. Alcance: SP03-T12 a SP15. Adoptadas por delegación expresa del promotor («puedes tomar tú las decisiones que creas necesarias») para poder completar y ensayar el sistema.

**No equivalen a la aprobación de la institución.** En desarrollo se activan solas para recorrer todas las funciones. En producción cada condición sigue cerrada hasta declararla en el entorno, y la operación responde 503 `POLICY_NOT_CONFIGURED`. Antes del piloto hay que confirmarlas o cambiarlas con el tutor y la facultad.

## Decisiones

| Referencia | Decisión | Dónde cambiarla |
| --- | --- | --- |
| Q03 vigencia | Un mes calendario de Cuba, con el último día completo. Extender o reactivar cuenta un mes desde ese momento; no se acumula. | `core/calendar.py` |
| Q03 aviso | Correo siete días locales antes. A una entidad se le envía a cada representante vigente. | `application/opportunities.py` |
| Q08, PB06 | Lo cerrado, vencido o retirado no es público (404) y su dueño lo conserva. | `modules/*/selectors/content.py` |
| Q08 moderación | Lo oculto no se extiende ni se reactiva; lo retirado tampoco se edita. | `application/opportunities.py` |
| RF45 | Se admite editar y retirar novedades y eventos. | condición `RF45_publication_mutation` |
| RF59 | Se admite filtrar perfiles por distinción de investigador. | condición `RF59_researcher_filter` |
| Q11 destacados | Duran 14 días. Los retira cualquiera con la función de destacar. | `application/publications.py` |
| PB03 verificación | Aprobar exige indicar el respaldo revisado. Nadie decide sobre sí mismo. | `application/academics.py` |
| PB03 dominios | Se registran con respaldo y se reconocen aparte. Se rechazan proveedores generales de correo. | `application/academics.py` |
| Q05 investigador | Se propone y se decide, o se concede directamente, siempre con justificación y ámbito. | `application/academics.py` |
| Delegación | Solo delega quien tiene la autorización inicial, un nivel. Delegables: revisar verificaciones, proponer y conceder distinción, destacar. | `modules/access/contracts/catalog.py` |
| PB04, Q04 entidades | La primera persona representante es quien solicita. Aprobar exige respaldo. Máximo tres solicitudes pendientes por persona. | `ORGANIZATION_ONBOARDING_KINDS` |
| Q12 | No se puede retirar a la última persona representante. | `application/organizations.py` |
| PB01, Q07 medidas | Solo afectan a quien publicó. Se restringen acciones concretas; nunca pedir revisión. | `modules/access/contracts/catalog.py` |
| Financiación | Monedas CUP, USD, EUR y MLC. Es un dato declarado: no hay pagos. | `FUNDING_CURRENCIES` |
| Teléfonos | Ocho dígitos se interpretan como número de Cuba (+53). | `core/contacts.py` |

## Diferencias y límites conocidos

- **API012:** el contrato describe 404 en el texto del permiso y lo omite en las respuestas. Se aplica el texto.
- **Restaurar contenido y terminar distinciones:** resuelto en [DR-E02](DR-E02-restaurar-contenido-y-retirar-distincion.md).
- **Motivo al retirar un destacado:** el contrato lo exige, pero la tabla no tiene dónde guardar el texto. Quedan persona, fecha y acción, no la explicación.
- **Reportes:** la cola muestra solo los abiertos. El reporte no identifica al autor; la interfaz lo obtiene del historial si quien modera también tiene `audit.read`.
- **SP03-T12:** el ensayo temprano de publicación y revocación se cubre con los casos reales y sus pruebas de concurrencia, no con una versión interna aparte.
- **SP17:** las medidas de rendimiento son de una máquina de desarrollo. La medición desde Cuba sigue pendiente.
