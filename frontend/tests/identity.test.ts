import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';
import { createServer } from 'vite';
import type { ViteDevServer } from 'vite';
import { ApiClientError } from '../src/api/errors.ts';
import { acceptedMessage, emptyValues, identityProblem, identitySubmission, validateIdentity } from '../src/features/identity/presentation.ts';
import type { IdentityFlow } from '../src/features/identity/presentation.ts';

const requestId = '11111111-1111-4111-8111-111111111111';
function apiError(code: string, fields: { path: string; code: string; message: string }[] = []) {
  return new ApiClientError('api', 400, requestId, { code, fields, request_id: requestId, message: 'Cuenta privada y datos internos que no deben presentarse.' });
}

test('las peticiones de presentación conservan secretos exactos y excluyen repetición o autoridad', () => {
  const values = { ...emptyValues(), email: '  prueba@example.invalid  ', password: '  Sintética-1234  ', repeat_password: '  Sintética-1234  ', statement: ' explicación ', reply_contact: ' contacto ' };
  assert.deepEqual(identitySubmission('register', values), { flow: 'register', email: 'prueba@example.invalid', password: '  Sintética-1234  ' });
  assert.deepEqual(identitySubmission('login', values), { flow: 'login', email: 'prueba@example.invalid', password: '  Sintética-1234  ' });
  assert.deepEqual(identitySubmission('request-reset', values), { flow: 'request-reset', email: 'prueba@example.invalid' });
  assert.deepEqual(identitySubmission('reset-password', values), { flow: 'reset-password', new_password: '  Sintética-1234  ' });
  assert.deepEqual(identitySubmission('confirm-email', values), { flow: 'confirm-email' });
  assert.deepEqual(identitySubmission('recover-account', values), { flow: 'recover-account', claimed_email: 'prueba@example.invalid', reply_contact: 'contacto', statement: 'explicación' });
});

test('la validación local no impone política de contraseña o dominio institucional', () => {
  assert.deepEqual(validateIdentity('register', { ...emptyValues(), email: 'privado@ejemplo', password: 'a', repeat_password: 'a' }), {});
  assert.deepEqual(validateIdentity('login', { ...emptyValues(), email: 'persona@example.invalid', password: '  válida  ' }), {});
  assert.ok(validateIdentity('register', { ...emptyValues(), email: 'sin-correo', password: 'una', repeat_password: 'otra' }).repeat_password);
  assert.ok(validateIdentity('login', emptyValues()).email);
  assert.ok(validateIdentity('login', emptyValues()).password);
});

test('los límites de correo y contraseña respetan el contrato y las contraseñas solo de espacios se rechazan', () => {
  const values = { ...emptyValues(), email: 'p'.repeat(238) + '@example.invalid', password: 'p'.repeat(128) };
  assert.equal(values.email.length, 254);
  assert.deepEqual(validateIdentity('login', values), {});
  assert.ok(validateIdentity('login', { ...values, email: 'p' + values.email }).email);
  assert.ok(validateIdentity('login', { ...values, password: values.password + 'p' }).password);
  assert.ok(validateIdentity('reset-password', { ...values, password: '  ', repeat_password: '  ' }).new_password);
});

test('recuperación privada exige sus tres campos y acota contacto y explicación', () => {
  assert.deepEqual(Object.keys(validateIdentity('recover-account', emptyValues())), ['claimed_email', 'reply_contact', 'statement']);
  const values = { ...emptyValues(), email: 'prueba@example.invalid', reply_contact: 'a'.repeat(238) + '@example.invalid', statement: 'b'.repeat(5000) };
  assert.deepEqual(validateIdentity('recover-account', values), {});
  const errors = validateIdentity('recover-account', { ...values, reply_contact: values.reply_contact + 'a', statement: values.statement + 'b' });
  assert.ok(errors.reply_contact); assert.ok(errors.statement);
});

test('la recuperación manual pide un nuevo correo y no acepta un contacto de otra clase', async () => {
  const values = { ...emptyValues(), email: 'prueba@example.invalid', reply_contact: '@usuario-telegram', statement: 'Caso sintético.' };
  assert.ok(validateIdentity('recover-account', values).reply_contact);
});

test('los errores de acceso no revelan existencia de cuentas ni deshabilitación', () => {
  const results = ['AUTH_REQUIRED', 'FORBIDDEN', 'VALIDATION_ERROR'].map(code => identityProblem('login', apiError(code, [{ path: 'email', code: 'missing', message: 'Correo privado inexistente.' }])));
  assert.deepEqual(results[0], results[1]); assert.deepEqual(results[1], results[2]);
  assert.deepEqual(results[0].fields, {});
  assert.doesNotMatch(JSON.stringify(results), /privad|inexistente|internos/);
});

test('solo se muestran errores de campos admitidos por cada formulario', () => {
  const result = identityProblem('register', apiError('VALIDATION_ERROR', [
    { path: 'email', code: 'invalid', message: 'Revisa el formato.' },
    { path: 'is_superuser', code: 'invalid', message: 'Campo de autoridad.' },
    { path: 'token', code: 'invalid', message: 'Secreto interno.' },
    { path: 'email', code: 'other', message: 'Error duplicado.' },
  ]));
  assert.deepEqual(result.fields, { email: 'Revisa el formato.' });
});

test('un conflicto de enlace no se presenta como una caducidad confirmada', () => {
  for (const flow of ['confirm-email', 'reset-password'] as const) {
    const problem = identityProblem(flow, apiError('STATE_CONFLICT'));
    assert.equal(problem.title, 'Este enlace ya no está disponible');
    assert.match(problem.message, /Puede haber caducado/);
  }
});

test('se distinguen límites, renovación CSRF, política pendiente y resultado incierto sin exponer excepciones', () => {
  assert.equal(identityProblem('login', apiError('THROTTLED')).title, 'Espera un momento');
  assert.match(identityProblem('register', apiError('CSRF_FAILED')).message, /no se repetirá automáticamente/);
  assert.match(identityProblem('recover-account', apiError('POLICY_NOT_CONFIGURED')).title, /todavía no está disponible/);
  assert.match(identityProblem('request-reset', new ApiClientError('timeout')).message, /Comprueba el estado/);
  assert.doesNotMatch(identityProblem('login', new Error('detalle privado')).message, /detalle privado/);
  assert.doesNotMatch(identityProblem('register', apiError('INTERNAL_ERROR')).message, /datos internos/);
});

test('los acuses uniformes no prometen entrega, nueva cuenta o recuperación concedida', () => {
  assert.match(acceptedMessage('register'), /Si el registro procede/);
  assert.match(acceptedMessage('request-reset'), /Si existe una cuenta/);
  assert.match(acceptedMessage('recover-account'), /no acredita por sí sola tu identidad/);
});

let server: ViteDevServer;
let render: (props: Record<string, unknown>) => Promise<string>;
let inspectRoute: (path: string) => Promise<{ fullPath: string; name: string; confirmation: string | null; reset: string | null }>;
let renderAccount: (account: unknown, access: unknown) => Promise<string>;
before(async () => {
  server = await createServer({ server: { middlewareMode: true, hmr: false, ws: false, watch: null }, appType: 'custom' });
  ({ renderIdentity: render, inspectIdentityRoute: inspectRoute, renderAccount } = await server.ssrLoadModule('/tests/render-identity.ts'));
});
after(async () => { await server?.close(); });

for (const flow of ['register', 'login', 'confirm-email', 'request-reset', 'reset-password', 'recover-account'] as IdentityFlow[]) {
  test(`pantalla ${flow}: etiquetas, descripciones y envío semántico sin tokens en el DOM`, async () => {
    const html = await render({ flow, hasLink: true, manualRecoveryAvailable: true, token: 'never-render-this-secret' });
    assert.match(html, /<h1 id="identity-title"/);
    assert.match(html, /<form[^>]*method="post"[^>]*novalidate/);
    assert.match(html, /<button[^>]*type="submit"/);
    assert.doesNotMatch(html, /never-render-this-secret|name="token"/);
    const ids = [...html.matchAll(/\sid="([^"]+)"/g)].map(match => match[1]);
    assert.equal(new Set(ids).size, ids.length);
    for (const label of html.matchAll(/for="([^"]+)"/g)) assert.ok(ids.includes(label[1]));
    for (const description of html.matchAll(/aria-describedby="([^"]+)"/g)) for (const id of description[1].split(' ')) assert.ok(ids.includes(id));
    if (['register', 'reset-password'].includes(flow)) assert.match(html, /autocomplete="new-password"/);
    if (flow === 'login') assert.match(html, /autocomplete="current-password"/);
  });
}

test('el envío deshabilita el conjunto y anuncia espera, sin abrir una segunda operación', async () => {
  const html = await render({ flow: 'register', state: 'submitting' });
  assert.match(html, /<fieldset disabled/); assert.match(html, /aria-busy="true"/);
  assert.match(html, /role="status" aria-live="polite"/);
});

test('los errores se escapan, se asocian al campo y permiten foco en el resumen', async () => {
  const html = await render({ flow: 'register', state: 'error', problem: { title: 'Revisa los datos', message: '<script>privado</script>', fields: { email: '<dato>' } } });
  assert.match(html, /role="alert"/); assert.match(html, /aria-invalid="true"/);
  assert.match(html, /&lt;script&gt;/); assert.doesNotMatch(html, /<script>/);
  assert.match(html, /tabindex="-1"/);
});

for (const state of ['invalid-link', 'expired-link', 'unavailable-link'] as const) {
  test(`enlace ${state}: no muestra una acción de consumo y ofrece salida segura`, async () => {
    const html = await render({ flow: 'reset-password', state, hasLink: true });
    assert.doesNotMatch(html, /<form|type="submit"/);
    assert.match(html, /href="\/recuperar-acceso"/);
    assert.match(html, /No se ha completado la operación/);
  });
}

test('sin enlace no se puede confirmar correo y la recuperación manual queda cerrada por defecto', async () => {
  assert.doesNotMatch(await render({ flow: 'confirm-email' }), /<form|type="submit"/);
  const manual = await render({ flow: 'recover-account' });
  assert.match(manual, /Esta vía todavía no está disponible/); assert.doesNotMatch(manual, /<form/);
  assert.doesNotMatch(await render({ flow: 'recover-account', state: 'accepted' }), /Solicitud recibida/);
  assert.doesNotMatch(await render({ flow: 'request-reset' }), /href="\/recuperacion-sin-correo"/);
});

test('aceptación y confirmación son estados distintos sin sesión o verificación institucional inventadas', async () => {
  const accepted = await render({ flow: 'register', state: 'accepted' });
  assert.match(accepted, /Solicitud recibida/); assert.doesNotMatch(accepted, /<form/);
  const confirmed = await render({ flow: 'confirm-email', state: 'success', hasLink: true });
  assert.match(confirmed, /Correo confirmado/); assert.match(confirmed, /no inicia una sesión/);
});

test('el guard real del router retira el fragmento antes de publicar la ruta y no consume', async () => {
  const result = await inspectRoute('/confirmar-correo#token=synthetic%3Aprivate');
  assert.deepEqual(result, { fullPath: '/confirmar-correo', name: 'identity-confirm-email', confirmation: 'synthetic:private', reset: null });
  assert.equal((await inspectRoute('/nueva-contrasena#token=synthetic')).reset, 'synthetic');
  assert.equal((await inspectRoute('/confirmar-correo?token=ignored')).confirmation, null);
});
test('mi cuenta distingue correo y respaldo, escapa organización/restricción y conserva una salida', async () => {
  const html = await renderAccount({ id: requestId, email: 'account-synthetic@example.invalid', email_confirmed: true, personal_verified: false }, {
    personal_verified: false, personal_capabilities: [], organization_contexts: [{ organization_id: requestId, representation_id: requestId, name: '<script>Entidad</script>', capabilities: [] }], restriction_summary: ['<img onerror="malicioso">'],
  });
  assert.match(html, /account-synthetic@example.invalid/); assert.match(html, /Confirmado/); assert.match(html, /Sin respaldo todavía/);
  assert.match(html, /Cerrar sesión/); assert.doesNotMatch(html, /Solicitar confirmación de correo/);
  assert.match(html, /&lt;script&gt;/); assert.match(html, /&lt;img/); assert.doesNotMatch(html, /<script>|<img onerror/);
});
test('mi cuenta no muestra una proyección de cuenta inesperada ni concede derechos por defecto', async () => {
  const html = await renderAccount({ email: 'private@example.invalid', is_staff: true }, {});
  assert.match(html, /No pudimos comprobar tu sesión/); assert.doesNotMatch(html, /private@example.invalid|is_staff|Correo de acceso/);
});
test('descartar el secreto después de un conflicto conserva la explicación de enlace no disponible', async () => {
  const html = await render({ flow: 'confirm-email', state: 'unavailable-link', hasLink: false });
  assert.match(html, /Este enlace ya no está disponible/); assert.match(html, /No se ha completado la operación/);
  assert.doesNotMatch(html, /Necesitas el enlace de tu correo|<form/);
});
