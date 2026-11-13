import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createApiClient } from '../src/api/client.ts';
import { ApiClientError } from '../src/api/errors.ts';
import { createIdentityService, isAccess, isAccount } from '../src/features/identity/service.ts';
import { createIdentitySession } from '../src/features/identity/session.ts';
import { createPrivateLinks } from '../src/features/identity/private-links.ts';
import { createIdentityJourney } from '../src/features/identity/journey.ts';
import type { IdentitySubmission } from '../src/features/identity/presentation.ts';

const id = '11111111-1111-4111-8111-111111111111';
const account = { id, email: 'synthetic@example.invalid', email_confirmed: false, personal_verified: false };
const access = { personal_verified: false, personal_capabilities: [], organization_contexts: [], restriction_summary: [] };
const csrf = 'a'.repeat(64), rotated = 'b'.repeat(64);
const reply = (data: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(data), { status, headers: { 'X-Request-ID': id, 'Content-Type': 'application/json' } });
const failure = (code: string, status = 403) => reply({ code, message: 'Mensaje público sintético.', fields: [], request_id: id }, status);
const invalid = (error: unknown) => error instanceof ApiClientError && error.kind === 'invalid-response';
const tick = () => new Promise<void>(resolve => setTimeout(resolve, 0));
function deferred<T>() { let resolve!: (value: T) => void; const promise = new Promise<T>(r => { resolve = r; }); return { promise, resolve }; }

test('el transporte conserva estado HTTP además de la proyección sin cambiar request()', async () => {
  const client = createApiClient(async () => reply({ message: 'Aceptación sintética' }, 202));
  assert.deepEqual(await client.requestResult('x/'), { status: 202, data: { message: 'Aceptación sintética' } });
  assert.deepEqual(await client.request('x/'), { message: 'Aceptación sintética' });
});

for (const change of [{ extra: 'privado' }, { id: 'invalid' }, { email: 'sin-formato' }, { email_confirmed: 1 }, { personal_verified: 'true' }, { email: 'x'.repeat(255) }]) {
  test(`AccountSelf rechaza forma o tipo ajeno: ${Object.keys(change)[0]}`, () => assert.equal(isAccount({ ...account, ...change }), false));
}
for (const change of [{ extra: true }, { personal_verified: 'true' }, { personal_capabilities: ['x'.repeat(81)] }, { restriction_summary: Array(101).fill('x') }, { organization_contexts: [{ organization_id: id, name: 'Entidad', representation_id: id, capabilities: [], private: true }] }]) {
  test(`AccessState rechaza forma o límites ajenos: ${Object.keys(change)[0]}`, () => assert.equal(isAccess({ ...access, ...change }), false));
}
test('cuenta y respaldo son hechos separados; un contexto organizacional no altera el respaldo personal', () => {
  assert.ok(isAccount({ ...account, personal_verified: true }));
  assert.ok(isAccess({ ...access, organization_contexts: [{ organization_id: id, name: 'Entidad sintética', representation_id: id, capabilities: ['directory.read'] }] }));
});

const flows: { input: IdentitySubmission; path: string; body: unknown; status: number; data: unknown }[] = [
  { input: { flow: 'register', email: account.email, password: '  Sintética-Exacta-1234  ' }, path: 'auth/register/', body: { email: account.email, password: '  Sintética-Exacta-1234  ' }, status: 202, data: { message: 'Aceptada' } },
  { input: { flow: 'login', email: account.email, password: '  Sintética-Exacta-1234  ' }, path: 'auth/login/', body: { email: account.email, password: '  Sintética-Exacta-1234  ' }, status: 200, data: { account, csrf_token: rotated } },
  { input: { flow: 'request-reset', email: account.email }, path: 'auth/password-resets/', body: { email: account.email }, status: 202, data: { message: 'Aceptada' } },
  { input: { flow: 'recover-account', claimed_email: account.email, reply_contact: 'contact-synthetic@example.invalid', statement: 'Alegación sintética' }, path: 'auth/recovery-requests/', body: { claimed_email: account.email, reply_contact: 'contact-synthetic@example.invalid', statement: 'Alegación sintética' }, status: 202, data: { message: 'Aceptada' } },
  { input: { flow: 'confirm-email' }, path: 'auth/email-confirmations/consume/', body: { token: 'synthetic:private-token' }, status: 200, data: { email_confirmed: true, personal_verified: false, automatic_verification_applied: false } },
  { input: { flow: 'reset-password', new_password: '  Contraseña-Nueva-1234  ' }, path: 'auth/password-resets/consume/', body: { token: 'synthetic:private-token', new_password: '  Contraseña-Nueva-1234  ' }, status: 204, data: undefined },
];
for (const row of flows) {
  test(`recorrido ${row.input.flow}: acción explícita, cuerpo cerrado y éxito solo tras respuesta`, async () => {
    const gate = deferred<Response>(); const posts: { url: string; body: unknown }[] = [];
    const client = createApiClient(async (url, init) => {
      if (url.endsWith('auth/csrf/')) return reply({ csrf_token: csrf });
      if (init.method === 'POST') { posts.push({ url, body: JSON.parse(String(init.body)) }); return gate.promise; }
      if (url.endsWith('me/access/')) return reply(access);
      return failure('AUTH_REQUIRED');
    });
    const links = createPrivateLinks();
    links.capture(row.input.flow === 'confirm-email' ? '/confirmar-correo' : '/nueva-contrasena', '#token=synthetic%3Aprivate-token');
    const session = createIdentitySession(client, links.clear);
    const journey = createIdentityJourney(row.input.flow, session, links);
    assert.equal(posts.length, 0);
    const pending = journey.submit({ ...row.input, extra: 'autoridad no admitida' } as unknown as IdentitySubmission);
    await tick();
    assert.equal(journey.state.phase, 'submitting');
    assert.deepEqual(posts, [{ url: '/api/v1/' + row.path, body: row.body }]);
    await journey.submit(row.input); assert.equal(posts.length, 1);
    gate.resolve(reply(row.data, row.status)); await pending;
    assert.equal(journey.state.phase, ['register', 'request-reset', 'recover-account'].includes(row.input.flow) ? 'accepted' : 'success');
    if (row.input.flow !== 'login') assert.notEqual(session.state.status, 'authenticated');
  });
  test(`recorrido ${row.input.flow}: rechaza un éxito HTTP con forma o estado incorrectos`, async () => {
    for (const wrong of [reply({ granted: true }), reply(row.data, row.status === 204 ? 200 : 201)]) {
      const client = createApiClient(async url => url.endsWith('auth/csrf/') ? reply({ csrf_token: csrf }) : wrong);
      const links = createPrivateLinks(); links.capture(row.input.flow === 'confirm-email' ? '/confirmar-correo' : '/nueva-contrasena', '#token=synthetic');
      const journey = createIdentityJourney(row.input.flow, createIdentitySession(client), links);
      await journey.submit(row.input); assert.equal(journey.state.phase, 'error');
    }
  });
}

test('un formulario permite corregir tras fallo y no publica el mensaje privado de una excepción', async () => {
  let posts = 0;
  const client = createApiClient(async url => {
    if (url.endsWith('auth/csrf/')) return reply({ csrf_token: csrf });
    posts++; return posts === 1 ? failure('VALIDATION_ERROR', 400) : reply({ message: 'Aceptada' }, 202);
  });
  const journey = createIdentityJourney('register', createIdentitySession(client), createPrivateLinks());
  await journey.submit(flows[0].input); assert.equal(journey.state.phase, 'error');
  journey.edit(); assert.equal(journey.state.phase, 'ready');
  await journey.submit(flows[0].input); assert.equal(journey.state.phase, 'accepted'); assert.equal(posts, 2);
});
test('salir de una pantalla impide que su respuesta tardía presente éxito', async () => {
  const gate = deferred<Response>();
  const client = createApiClient(async url => url.endsWith('auth/csrf/') ? reply({ csrf_token: csrf }) : gate.promise);
  const journey = createIdentityJourney('register', createIdentitySession(client), createPrivateLinks());
  const pending = journey.submit(flows[0].input); await tick(); journey.dispose();
  gate.resolve(reply({ message: 'Aceptada' }, 202)); await pending;
  assert.notEqual(journey.state.phase, 'accepted');
});
test('sin token no se consume un enlace y el conflicto retira el secreto sin inventar caducidad', async () => {
  let posts = 0;
  const client = createApiClient(async url => url.endsWith('auth/csrf/') ? reply({ csrf_token: csrf }) : (posts++, failure('STATE_CONFLICT', 409)));
  const links = createPrivateLinks(); const session = createIdentitySession(client);
  const missing = createIdentityJourney('confirm-email', session, links); await missing.submit({ flow: 'confirm-email' }); assert.equal(posts, 0);
  links.capture('/confirmar-correo', '#token=synthetic');
  const journey = createIdentityJourney('confirm-email', session, links); await journey.submit({ flow: 'confirm-email' });
  assert.equal(journey.state.phase, 'unavailable-link'); assert.equal(links.read('confirm-email'), null); assert.match(journey.state.problem!.message, /Puede haber caducado/);
});

test('login instala CSRF renovado y logout limpia cuenta, permisos, enlaces y caché', async () => {
  let bootstraps = 0; const logoutCsrf: (string | null)[] = [];
  const client = createApiClient(async (url, init) => {
    if (url.endsWith('auth/csrf/')) { bootstraps++; return reply({ csrf_token: bootstraps === 1 ? csrf : rotated }); }
    if (url.endsWith('auth/login/')) return reply({ account, csrf_token: rotated });
    if (url.endsWith('me/access/')) return reply(access);
    if (url.endsWith('auth/logout/')) { logoutCsrf.push(new Headers(init.headers).get('X-CSRFToken')); return reply(undefined, 204); }
    if (url.endsWith('me/email-confirmations/')) { assert.equal(new Headers(init.headers).get('X-CSRFToken'), rotated); return reply({ message: 'Aceptada' }, 202); }
    return failure('AUTH_REQUIRED');
  });
  const links = createPrivateLinks(); const session = createIdentitySession(client, links.clear);
  await session.login(account.email, 'sintética'); await tick();
  assert.deepEqual(session.state.account, account); assert.deepEqual(session.state.access, access);
  await session.service.requestConfirmation(); assert.equal(bootstraps, 1);
  links.capture('/confirmar-correo', '#token=synthetic');
  const epoch = session.state.privacyEpoch;
  await session.logout();
  assert.equal(session.state.status, 'anonymous'); assert.equal(session.state.account, null); assert.equal(session.state.access, null);
  assert.equal(links.read('confirm-email'), null); assert.ok(session.state.privacyEpoch > epoch); assert.deepEqual(logoutCsrf, [rotated]);
  await client.prepareCsrf(); assert.equal(bootstraps, 3);
});
test('un cierre no confirmado retira datos privados sin fingir éxito y admite reintento explícito', async () => {
  let posts = 0;
  const client = createApiClient(async (url) => {
    if (url.endsWith('auth/csrf/')) return reply({ csrf_token: csrf });
    if (url.endsWith('me/access/')) return reply(access);
    if (url.endsWith('me/')) return reply(account);
    return ++posts === 1 ? failure('INTERNAL_ERROR', 500) : reply(undefined, 204);
  });
  const session = createIdentitySession(client); await session.refresh();
  await assert.rejects(session.logout());
  assert.equal(session.state.status, 'unavailable'); assert.equal(session.state.logoutUncertain, true); assert.equal(session.state.account, null); assert.equal(session.state.access, null);
  await session.logout(); assert.equal(session.state.status, 'anonymous'); assert.equal(posts, 2);
});
test('una consulta antigua de cuenta no repone datos después de salir', async () => {
  const gate = deferred<Response>();
  const client = createApiClient(async url => {
    if (url.endsWith('auth/csrf/')) return reply({ csrf_token: csrf });
    if (url.endsWith('auth/logout/')) return reply(undefined, 204);
    return gate.promise;
  });
  const session = createIdentitySession(client); const pending = session.refresh();
  await session.logout(); gate.resolve(reply(account)); await pending;
  assert.equal(session.state.account, null); assert.equal(session.state.access, null); assert.equal(session.state.status, 'anonymous');
});
test('una consulta antigua de permisos no repone contextos después de salir', async () => {
  const gate = deferred<Response>();
  const client = createApiClient(async url => {
    if (url.endsWith('auth/csrf/')) return reply({ csrf_token: csrf });
    if (url.endsWith('auth/logout/')) return reply(undefined, 204);
    if (url.endsWith('me/')) return reply(account);
    return gate.promise;
  });
  const session = createIdentitySession(client); const pending = session.refresh(); await tick();
  await session.logout(); gate.resolve(reply(access)); await pending;
  assert.equal(session.state.account, null); assert.equal(session.state.access, null);
});
test('una respuesta de login anterior a invalidación no instala identidad ni CSRF', async () => {
  const gate = deferred<Response>(); let bootstraps = 0;
  const client = createApiClient(async url => url.endsWith('auth/csrf/') ? (bootstraps++, reply({ csrf_token: csrf })) : gate.promise);
  const session = createIdentitySession(client); const pending = session.login(account.email, 'sintética'); await tick(); session.invalidate();
  gate.resolve(reply({ account, csrf_token: rotated })); await assert.rejects(pending);
  assert.equal(session.state.account, null); assert.equal(await client.prepareCsrf(), csrf); assert.equal(bootstraps, 2);
});
test('al iniciar otro acceso se descartan los permisos previos aunque falle la credencial nueva', async () => {
  let email = account.email;
  const client = createApiClient(async url => {
    if (url.endsWith('auth/csrf/')) return reply({ csrf_token: csrf });
    if (url.endsWith('me/')) return reply({ ...account, email });
    if (url.endsWith('me/access/')) return reply(access);
    return failure('FORBIDDEN');
  });
  const session = createIdentitySession(client); await session.refresh(); email = 'otro@example.invalid';
  await assert.rejects(session.login(email, 'incorrecta')); assert.equal(session.state.account, null); assert.equal(session.state.access, null);
});
test('una sesión válida conserva su cuenta si falla la proyección de derechos, sin inventarlos', async () => {
  const client = createApiClient(async url => url.endsWith('me/') ? reply(account) : failure('POLICY_NOT_CONFIGURED', 503));
  const session = createIdentitySession(client); await session.refresh();
  assert.equal(session.state.status, 'authenticated'); assert.equal(session.state.access, null); assert.equal(session.state.accessUnavailable, true);
});
test('bootstrap anónimo no borra el enlace inicial, y no confunde falta de conexión con sesión cerrada', async () => {
  for (const response of [failure('AUTH_REQUIRED'), failure('SERVICE_UNAVAILABLE', 503)]) {
    const links = createPrivateLinks(); links.capture('/confirmar-correo', '#token=synthetic');
    const session = createIdentitySession(createApiClient(async () => response), links.clear); await session.refresh();
    assert.equal(links.read('confirm-email'), 'synthetic');
    assert.equal(session.state.status, response.status === 403 ? 'anonymous' : 'unavailable');
  }
});
test('las mutaciones de sesión se serializan en el cliente y no disparan un segundo POST', async () => {
  const gate = deferred<Response>(); let posts = 0;
  const client = createApiClient(async url => url.endsWith('auth/csrf/') ? reply({ csrf_token: csrf }) : (posts++, gate.promise));
  const session = createIdentitySession(client); const pending = session.logout(); await tick();
  await assert.rejects(session.login(account.email, 'sintética')); await assert.rejects(session.logout()); assert.equal(posts, 1);
  gate.resolve(reply(undefined, 204)); await pending;
});
test('logout y peticiones de confirmación exigen su estado HTTP contractual', async () => {
  for (const operation of ['logout', 'requestConfirmation'] as const) {
    const service = createIdentityService(createApiClient(async url => url.endsWith('auth/csrf/') ? reply({ csrf_token: csrf }) : reply({ message: 'Aceptada' }, 200)));
    await assert.rejects(service[operation](), invalid);
  }
});

test('confirmar un enlace ajeno no copia sus respaldos al titular de la sesión', async () => {
  const client = createApiClient(async url => {
    if (url.endsWith('auth/csrf/')) return reply({ csrf_token: csrf });
    if (url.endsWith('consume/')) return reply({ email_confirmed: true, personal_verified: true, automatic_verification_applied: true });
    if (url.endsWith('me/')) return reply(account);
    return reply(access);
  });
  const session = createIdentitySession(client); await session.refresh();
  const links = createPrivateLinks(); links.capture('/confirmar-correo', '#token=synthetic-other-account');
  const journey = createIdentityJourney('confirm-email', session, links); await journey.submit({ flow: 'confirm-email' }); await tick();
  assert.equal(journey.state.phase, 'success'); assert.equal(session.state.account?.email_confirmed, false); assert.equal(session.state.account?.personal_verified, false);
});
test('cambiar una contraseña vuelve a consultar la sesión sin inventar salida o entrada de otra cuenta', async () => {
  const client = createApiClient(async url => {
    if (url.endsWith('auth/csrf/')) return reply({ csrf_token: csrf });
    if (url.endsWith('consume/')) return reply(undefined, 204);
    if (url.endsWith('me/')) return reply(account);
    return reply(access);
  });
  const links = createPrivateLinks(); const session = createIdentitySession(client, links.clear); await session.refresh();
  links.capture('/nueva-contrasena', '#token=synthetic-other-account');
  const journey = createIdentityJourney('reset-password', session, links);
  await journey.submit({ flow: 'reset-password', new_password: 'sintética' }); await tick();
  assert.equal(journey.state.phase, 'success'); assert.equal(session.state.status, 'authenticated'); assert.equal(session.state.account?.id, account.id);
  assert.equal(links.read('reset-password'), null);
});
test('una consulta que detecta otra cuenta descarta el contexto anterior y los enlaces guardados', async () => {
  let current = account;
  const client = createApiClient(async url => url.endsWith('me/') ? reply(current) : reply(access));
  const links = createPrivateLinks(); const session = createIdentitySession(client, links.clear); await session.refresh();
  links.capture('/confirmar-correo', '#token=synthetic'); const epoch = session.state.privacyEpoch;
  current = { ...account, id: '22222222-2222-4222-8222-222222222222', email: 'other-synthetic@example.invalid' };
  await session.refresh();
  assert.equal(session.state.account?.id, current.id); assert.ok(session.state.privacyEpoch > epoch); assert.equal(links.read('confirm-email'), null);
});

for (const flow of ['confirm-email', 'reset-password'] as const) {
  test(`un resultado tardío de ${flow} no confirma un enlace nuevo`, async () => {
    const gate = deferred<Response>();
    const client = createApiClient(async (url, init) => {
      if (url.endsWith('auth/csrf/')) return reply({ csrf_token: csrf });
      if (init.method === 'POST') return gate.promise;
      return failure('AUTH_REQUIRED');
    });
    const links = createPrivateLinks(); const session = createIdentitySession(client, links.clear);
    const path = flow === 'confirm-email' ? '/confirmar-correo' : '/nueva-contrasena';
    links.capture(path, '#token=old-synthetic');
    const journey = createIdentityJourney(flow, session, links);
    const pending = journey.submit(flow === 'confirm-email' ? { flow } : { flow, new_password: 'sintética' });
    await tick(); links.capture(path, '#token=new-synthetic');
    gate.resolve(flow === 'confirm-email' ? reply({ email_confirmed: true, personal_verified: false, automatic_verification_applied: false }) : reply(undefined, 204));
    await pending; assert.equal(journey.state.phase, 'ready');
  });
}
