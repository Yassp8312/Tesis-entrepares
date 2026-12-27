# DR-E02: restaurar contenido y retirar una distinción

Fecha: 27 de diciembre de 2026. Pedido expreso del promotor. Amplía el contrato de API de 99 a 103 operaciones, sin cambios de esquema ni migraciones.

| Operación | Ruta | Permiso |
| --- | --- | --- |
| API100 | `GET /administration/hidden-content/` | `moderation.review` |
| API101 | `POST /administration/hidden-content/restore/` | `moderation.review`, nunca sobre contenido propio |
| API102 | `GET /academic/researcher-awards/` | `academics.researcher.award`, solo su ámbito |
| API103 | `POST /academic/researcher-awards/{award_id}/end/` | `academics.researcher.award` en el ámbito, nunca sobre la propia |

## Reglas

- **Ocultar** se puede revertir. **Retirar** contenido es definitivo, y la interfaz lo avisa antes de decidir.
- Restaurar no cambia la vigencia: si venció mientras estaba oculto, su dueño puede reactivarlo.
- Restaurar no levanta las medidas a la persona; esas se resuelven en su revisión.
- El motivo se añade a la decisión que ocultó el contenido, precedido de `[Restaurado]`. El resultado y el autor originales no cambian.
- Retirar una distinción conserva la concesión, sus fechas y quién la retiró (`ended_at`, `ended_by`, que ya existían). El motivo se añade con `[Retirada]`. Puede concederse de nuevo.
- Ambas acciones quedan en el historial y exigen motivo.

El contrato ampliado es `docs/contratos/openapi.json`. La copia de la carpeta DSRM conserva el diseño original de 99 operaciones.
