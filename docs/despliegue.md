# Despliegue y operación

Guía para una sola máquina Linux o un proveedor equivalente. No se ha desplegado todavía: falta elegir el servidor (pendiente del promotor y la institución).

## Qué hace falta

- Python 3.13.17, uv 0.13.6, Node 24.18.0, npm 11.16.0 y PostgreSQL 17.
- Un dominio con HTTPS. El proxy debe **sobrescribir** `X-Forwarded-Proto` y `X-Forwarded-For`.
- Un servidor SMTP con TLS.
- Un planificador (cron) y un lugar cifrado para las copias, fuera de la máquina.

## Variables de producción

| Variable | Valor |
| --- | --- |
| `DJANGO_SETTINGS_MODULE` | `config.settings.production` |
| `DJANGO_SECRET_KEY` | Aleatoria, 50 caracteres o más. Cambiarla cierra sesiones e invalida enlaces. |
| `DJANGO_ALLOWED_HOSTS` | Dominio exacto |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://dominio` |
| `DJANGO_TRUST_PROXY_SSL_HEADER` | `true` solo si el proxy sobrescribe la cabecera |
| `IDENTITY_TRUSTED_PROXY_NETWORKS` | Red del proxy, para limitar por dirección real |
| `POSTGRES_HOST`, `_PORT`, `_DB`, `_USER`, `_PASSWORD` | Base y cuenta de la aplicación |
| `POSTGRES_SSLMODE` | `require` por omisión; `disable` solo en la misma máquina |
| `EMAIL_HOST`, `_PORT`, `_HOST_USER`, `_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | Correo saliente |
| `EMAIL_CONFIRMATION_PUBLIC_ORIGIN` | `https://dominio`, usado en todos los enlaces |

Las condiciones de [DR-E01](decisiones/DR-E01-decisiones-operativas-provisionales.md) se declaran cuando estén acreditadas. Cada valor es la referencia al documento que la aprueba:

| Variable | Contenido |
| --- | --- |
| `ACCESS_POLICY_REFERENCES` | JSON `{"condición": "referencia"}`. Las condiciones están en `backend/config/demo.py`. |
| `ACCESS_TRUSTED_ROOT_IDS` | Autorizaciones iniciales confiadas |
| `ACCESS_ALLOWED_AUDIT_TYPES` | Tipos consultables en el historial |
| `ORGANIZATION_ONBOARDING_KINDS` | Clases de entidad admitidas |
| `EMAIL_CONFIRMATION_DOMAIN_PROCEDURE` | Referencia del procedimiento de dominios |
| `RECOVERY_PROCEDURE`, `RECOVERY_TRUSTED_ROOT_IDS` | Recuperación manual (`DR-SP03-T06-01`) |

## Publicar una versión

```bash
scripts/copia_seguridad.py crear --destino /ruta/cifrada      # con el Python de .venv
scripts/preparar_despliegue.sh
.venv/bin/python backend/manage.py migrate --noinput
.venv/bin/python backend/manage.py sync_capabilities
.venv/bin/gunicorn config.wsgi --chdir backend --workers 3 --bind 127.0.0.1:8000
```

Para volver atrás se activa la versión anterior del código. Esta entrega no cambia el esquema.

La primera autoridad se crea con [autoridad inicial](autoridad-inicial.md). `seed_demo` se niega a ejecutarse en producción.

## Tareas periódicas

```cron
*/5 * * * *  manage.py run_scheduled_tasks      # vencimientos, avisos y correo
17  * * * *  manage.py prune_identity_limits    # contadores vencidos
23  3 * * *  manage.py clearsessions
41  2 * * *  copia_seguridad.py crear --destino /ruta/cifrada
```

`run_scheduled_tasks` escribe una línea con hora, cantidades y duración: si deja de aparecer, los avisos no salen. Puede repetirse sin duplicar mensajes.

## Copias

`scripts/copia_seguridad.py comprobar --copia ARCHIVO.dump` restaura en una base efímera, compara tablas y recuentos y la elimina. Conviene hacerlo cada semana; una copia sin ensayar no cuenta. `restaurar` solo acepta una base vacía. La versión de `pg_dump` debe ser 17 o posterior.

Contienen datos personales: cifrarlas, limitar el acceso y fijar con la institución cuánto se guardan.

## Si algo falla

| Señal | Causa probable |
| --- | --- |
| 503 `POLICY_NOT_CONFIGURED` | Falta declarar la condición de esa función |
| 429 | Límite de intentos. Si afecta a todos, revisar `IDENTITY_TRUSTED_PROXY_NETWORKS`. Un campus que sale por una sola dirección comparte cuota: ampliarla en `IDENTITY_LIMITS_OVERRIDES` |
| 403 `CSRF_FAILED` en todo | Origen o cabecera HTTPS del proxy mal configurados |
| No llegan correos | Tarea periódica detenida o SMTP. Revisar la salida de `deliver_outbox` |
| Error con identificador | Buscar ese `X-Request-ID` en los registros y en el historial |
