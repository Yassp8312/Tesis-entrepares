# Pantallas de identidad

Actualización SP03-T11: el contacto privado de recuperación es un nuevo correo, con tipo email y hasta 254 caracteres, conforme al procedimiento DR-SP03-T06-01 y a la API vigente. Las referencias genéricas de contacto de T01 conservan su carácter histórico.

Actualización SP03-T10: los [recorridos de cuenta](recorridos-cuenta.md) ya conectan las pantallas con API real, sesión nativa, renovación CSRF y limpieza de datos privados. La vista previa conserva sus datos simulados; los resultados históricos del incremento original permanecen identificados más abajo.

**SP03-T01 · 9 de noviembre de 2026.** Se completa el diseño de seis pantallas reutilizables con la identidad de Entrepares. Se mantienen la tipografía local, papel/terracota/tinta, símbolo, componentes comunes y pie del proyecto.

Esta entrega es de presentación: las pantallas emiten intenciones internas y reciben estados de su coordinador. Los casos reales de cuenta, CSRF, firma y recuperación corresponden a SP03-T02–T09; la conexión de los recorridos a la API corresponde a **SP03-T10**. La portada y las rutas públicas continúan describiendo la disponibilidad real del producto.

## Revisar la propuesta

Desde `frontend`, ejecutar:

```powershell
npm run dev
```

Abrir [la vista previa local](http://127.0.0.1:5173/tests/fixtures/identity.html#/registro). La franja superior identifica la simulación y permite elegir pantalla, estado y disponibilidad ficticia del procedimiento sin correo. Usar exclusivamente datos ficticios. El formulario no consulta la API, registra personas o envía correos. Su respuesta local simula una espera y un resultado; no constituye evidencia del servidor o del piloto.

La maqueta usa rutas con hash y el App compartido. Su adaptador de vista previa conserva el salto al contenido sin convertir el ancla en una ruta. La aplicación pública conserva su historial HTML5. Los archivos `tests/fixtures` y las pantallas todavía no conectadas no forman parte de la compilación de producción; no se añaden rutas públicas de identidad en T01.

## Recorridos y datos

| Pantalla / ruta prevista | Datos de presentación | Contrato de integración posterior |
| --- | --- | --- |
| Registro · `/registro` | Correo, contraseña y repetición local | API002 · `email`, `password` |
| Entrada · `/entrar` | Correo y contraseña actual | API003 · `email`, `password` |
| Confirmación · `/confirmar-correo` | Acción explícita para confirmar; no se pide pegar el enlace | API007 · `token` incorporado por el coordinador |
| Solicitud de enlace · `/recuperar-acceso` | Correo | API008 · `email` |
| Nueva contraseña · `/restablecer-contrasena` | Contraseña nueva y repetición local | API009 · `new_password` y `token` incorporado por el coordinador |
| Recuperación sin correo · `/recuperacion-sin-correo` | Correo alegado, contacto privado y explicación | API010 · `claimed_email`, `reply_contact`, `statement`; PB02/Q13 |

El registro no recoge universidad, méritos, capacidades, identificadores del actor o estado de verificación. Las condiciones académicas y el perfil conservan sus procesos. Escribir un correo institucional no concede autoridad ni verificación.

`presentation.ts` define flujos, campos y eventos discriminados. El atributo `flow` de `IdentitySubmission` es **metadato interno de coordinación**, no una propiedad admitida en el JSON de la API. El futuro adaptador debe construir el cuerpo correspondiente al contrato, incorporar el token cuando proceda y validar la respuesta. La pantalla no firma, valida, persiste o incorpora un token a una URL; `hasLink` solo indica que el coordinador dispone de un enlace, sin acreditar su validez.

La repetición de contraseña no sale del formulario. El correo se recorta en sus extremos; la contraseña conserva exactamente espacios y caracteres. Los límites son 254 caracteres para correo, 128 para contraseña, 1000 para contacto privado y 5000 para explicación. La validación local comprueba presencia, una forma básica de correo, límites y coincidencia; la validación definitiva y la política de contraseña siguen en el servidor. No se impone una lista de dominios, una longitud mínima nueva o privilegios desde el cliente.

La confirmación requiere una acción explícita. Mostrar una pantalla o abrir un enlace no produce una solicitud de consumo. Sin enlace, o en los estados de enlace inválido, caducado o no disponible, se retira el formulario y se ofrece una salida segura. En restablecimiento se puede solicitar otro enlace por la vía de correo existente en el contrato. No se inventa un endpoint de reenvío de confirmaciones.

## Estados, mensajes y accesibilidad

`IdentityScreen.vue` recibe `ready`, `submitting`, `accepted`, `success`, `error` y los estados de enlace. El coordinador aplicará `accepted` a registro y solicitudes de recuperación después de un 202 validado; `success` requiere el resultado correcto de entrada, confirmación o consumo de restablecimiento. El componente no determina esos resultados. La vista previa los simula y lo indica permanentemente.

| Situación de contrato | Presentación |
| --- | --- |
| Registro / recuperación aceptados | «Solicitud recibida», con explicación condicional uniforme; no promete cuenta creada, correo entregado o recuperación concedida |
| Acceso rechazado: `AUTH_REQUIRED`, `FORBIDDEN` o `VALIDATION_ERROR` | Misma explicación para correo y contraseña, sin distinguir cuentas inexistentes o deshabilitadas |
| Validación de otros formularios | Mensajes públicos de campos admitidos y aviso general; se ignoran rutas ajenas al formulario |
| `THROTTLED` | Pedir esperar, sin inventar un plazo que el contrato no proporciona |
| `CSRF_FAILED` | Indicar una nueva comprobación, sin repetir automáticamente la mutación |
| `POLICY_NOT_CONFIGURED` | Vía no disponible; no se concede acceso por solicitarla |
| Conflicto o ausencia de enlace | «Este enlace ya no está disponible»; un `STATE_CONFLICT` genérico no demuestra específicamente caducidad |
| Red / plazo / respuesta inesperada | Explicación del transporte común; comprobar el estado antes de repetir una operación incierta |

OpenAPI especifica forma, códigos y semántica, sin fijar todos los literales españoles de validación. Este catálogo concreta su presentación; las próximas tareas deben mantener mensajes públicos compatibles. Los estados específicamente «inválido» o «caducado» de la maqueta muestran diseños posibles; no se deducen de un código genérico ni de un reloj del navegador.

Cada campo conserva etiqueta visible, obligatoriedad, ayuda asociada, error y `aria-invalid`. Los errores locales llevan el foco al primer campo inválido. Los errores del coordinador y los resultados usan un resumen con foco y anuncios accesibles. Durante el envío se deshabilita el conjunto, se anuncia la espera y se impiden nuevos eventos de envío. Los errores no dependen solo del color.

Los campos de contraseña admiten gestores mediante `current-password` o `new-password`, pegar contenido y mostrar/ocultar mediante un control con estado accesible. Los formularios declaran método POST; la acción de Vue impide la navegación nativa. Al cambiar de flujo o completar una operación se limpian los valores privados de la presentación. No se introducen credenciales en consola o almacenamiento web. Los textos del servidor se renderizan escapados y se admiten solo campos del formulario correspondiente.

La vía sin correo está **cerrada por defecto**. `manualRecoveryAvailable` controla su presentación y la maqueta permite simularla. Esta bandera no es una autorización: API010 deberá comprobar en servidor el procedimiento privado configurado y las condiciones PB02/Q13 antes de habilitarla. Recoger una alegación o un contacto de respuesta no acredita identidad ni autoriza cambiar credenciales.

## Comprobaciones y límites

```powershell
cd frontend
npm test
npm run typecheck
npm run build
npm run check:deps
```

Pasaron **91 pruebas del cliente**, incluidas 23 nuevas: datos de intenciones, límites, uniformidad del acceso, campos permitidos, errores de enlace, ausencia de secretos en el DOM, estados de envío, etiquetas/descripciones, escape, condiciones de recuperación y preservación del alcance público. Los renderizadores SSR desactivan también WebSocket en Vite 8 para no competir por un puerto durante las pruebas paralelas. No se añaden dependencias.

La revisión en navegador cubrió composición a 1280 y 727 píxeles, las seis pantallas a 390/320 sin desbordamiento observado, navegación entre pantallas, salto al contenido, envío por teclado, primer campo inválido, repetición de contraseña, mostrar/ocultar, bloqueo durante espera y foco del acuse uniforme simulado. También comprobó cuatro estados sin consumo del enlace y la vía manual cerrada/abierta de forma simulada. No hubo errores o advertencias de consola en los recorridos observados. Se corrigió un espacio entre palabras al ocultar saltos de línea en móvil.

Las capturas, JUnit y observaciones detalladas se conservan en `.cache` y su resumen está en [pantallas-identidad.json](evidencias/pantallas-identidad.json). Tipos, compilación, dependencias y límites arquitectónicos pasaron. No se modifican servidor, modelos, migraciones o datos y no se repite la suite PostgreSQL por este cambio de presentación.

Trazabilidad: **WI07/WI30; DV03–DV06; M01; RNF02/04/07/08/11; API002/003/007/008/009/010**. T01 aporta el diseño de identidad; no termina WI07/WI30 completos, acredita conformidad WCAG exhaustiva, integra sesiones reales o produce resultados del piloto. La conexión real, comprobación de respuestas, rotación CSRF, limpieza de estado global al salir y tratamiento de enlaces privados se ensayarán en los incrementos correspondientes.

Siguiente: **SP03-T02 · Registrar cuentas y comprobaciones**, sin sesión o privilegios automáticos y con respuesta uniforme para correos existentes.
