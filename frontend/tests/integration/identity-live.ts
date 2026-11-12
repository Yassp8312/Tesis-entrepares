// Integración real invocada por pytest, con servidor y datos sintéticos efímeros.
import assert from 'node:assert/strict';
import { createApiClient } from '../../src/api/client.ts';
import { ApiClientError } from '../../src/api/errors.ts';
import { createIdentitySession } from '../../src/features/identity/session.ts';
import { createIdentityJourney } from '../../src/features/identity/journey.ts';
import { createPrivateLinks } from '../../src/features/identity/private-links.ts';

let stage = 'input';
try {
  let input = ''; for await (const chunk of process.stdin) input += chunk;
  const source = JSON.parse(input) as { origin: string; email: string; password: string; newPassword: string; confirmation: string; reset: string };
  assert.equal(new URL(source.origin).hostname, 'localhost');
  const cookies = new Map<string, string>();
  const calls: { path: string; method: string; status: number }[] = [];
  const client = createApiClient(async (path, init) => {
    const url = new URL(path, source.origin); assert.equal(url.origin, source.origin);
    const headers = new Headers(init.headers); headers.set('Origin', source.origin);
    if (cookies.size) headers.set('Cookie', [...cookies].map(([key, value]) => `${key}=${value}`).join('; '));
    const response = await fetch(url, { ...init, headers });
    for (const item of response.headers.getSetCookie()) {
      const [pair] = item.split(';'); const at = pair.indexOf('=');
      const key = pair.slice(0, at); const value = pair.slice(at + 1);
      if (value) cookies.set(key, value); else cookies.delete(key);
    }
    calls.push({ path, method: init.method ?? 'GET', status: response.status });
    return response;
  });
  const links = createPrivateLinks(); const session = createIdentitySession(client, links.clear);
  stage = 'anonymous'; await session.refresh(); assert.equal(session.state.status, 'anonymous');
  stage = 'registration';
  const registration = createIdentityJourney('register', session, links);
  await registration.submit({ flow: 'register', email: 'new-http-synthetic@example.invalid', password: source.password });
  assert.equal(registration.state.phase, 'accepted'); await session.refresh(); assert.equal(session.state.status, 'anonymous');
  stage = 'confirmation'; links.capture('/confirmar-correo', '#token=' + encodeURIComponent(source.confirmation));
  const confirmation = createIdentityJourney('confirm-email', session, links);
  const before = calls.length; assert.equal(confirmation.state.phase, 'ready'); assert.equal(calls.length, before);
  await confirmation.submit({ flow: 'confirm-email' }); assert.equal(confirmation.state.phase, 'success');
  assert.equal(links.read('confirm-email'), null);
  stage = 'double-consumption';
  await assert.rejects(session.service.confirm(source.confirmation), error => error instanceof ApiClientError && error.problem?.code === 'STATE_CONFLICT');
  stage = 'reset-request'; await session.service.requestReset(source.email);
  stage = 'reset-consumption'; links.capture('/nueva-contrasena', '#token=' + encodeURIComponent(source.reset));
  const reset = createIdentityJourney('reset-password', session, links);
  await reset.submit({ flow: 'reset-password', new_password: source.newPassword }); assert.equal(reset.state.phase, 'success');
  await session.refresh(); assert.equal(session.state.status, 'anonymous');
  stage = 'invalid-old-password'; await assert.rejects(session.login(source.email, source.password));
  stage = 'login'; await session.login(source.email, source.newPassword); await session.refresh();
  assert.equal(session.state.status, 'authenticated'); assert.equal(session.state.account?.email_confirmed, true); assert.equal(session.state.account?.personal_verified, false);
  assert.equal(session.state.access?.personal_verified, false); assert.deepEqual(session.state.access?.organization_contexts, []);
  stage = 'confirmation-request-with-renewed-csrf'; await session.service.requestConfirmation();
  stage = 'manual-recovery'; await session.service.recover(source.email, 'synthetic-reply@example.invalid', 'Solicitud sintética de prueba.');
  stage = 'logout'; await session.logout(); assert.equal(session.state.account, null); assert.equal(session.state.access, null);
  await session.refresh(); assert.equal(session.state.status, 'anonymous');
  assert.ok(calls.every(call => !call.path.includes('token=') && !call.path.includes('@')));
  process.stdout.write(JSON.stringify({ ok: true, requests: calls.length, postRequests: calls.filter(call => call.method === 'POST').length, checks: ['registration', 'confirmation', 'single-use', 'reset', 'exact-password', 'session', 'csrf', 'access', 'recovery', 'logout'] }));
} catch (error) {
  process.stdout.write(JSON.stringify({ ok: false, stage, errorType: error instanceof Error ? error.name : 'Unknown' }));
  process.exitCode = 1;
}
