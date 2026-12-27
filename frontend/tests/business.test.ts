import assert from 'node:assert/strict';
import test from 'node:test';
import { createMemoryHistory } from 'vue-router';
import { createBusinessApi } from '../src/api/business.ts';
import type { ApiClient } from '../src/api/client.ts';
import { ApiClientError } from '../src/api/errors.ts';
import { opportunityPublic, visibleContact } from '../src/api/contracts.ts';
import { list, nullable, object, text, webUrl } from '../src/api/shape.ts';
import { emptyMeasure, measureBody, measureProblems } from '../src/features/governance/measures.ts';
import { amount, day, lastDay, summary } from '../src/features/shared/labels.ts';
import { managedPaths } from '../src/features/shared/managed.ts';
import { describe, fieldErrors } from '../src/features/shared/problems.ts';
import { createAppRouter } from '../src/router.ts';

const ID = '4b0f5f0e-6c1c-4f5e-9d0a-8f3f1c0d2e10';
const opportunity = { id: ID, title: 'Título', description: 'Texto', area: 'Área', responsible_label: 'Persona', needs: [{ description: 'Algo', discipline_id: null }], funding: null, public_contacts: [{ kind: 'email', value: 'a@example.org', label: null, external_url: 'mailto:a@example.org' }], owner: { kind: 'personal' }, lifecycle: 'active', published_at: '2026-12-27T12:00:00Z', expires_at: '2027-01-28T04:00:00Z', is_highlighted: false };

test('las proyecciones son cerradas: un campo de más, de menos o de otro tipo se rechaza', () => {
  assert.ok(opportunityPublic.check(opportunity));
  assert.equal(opportunityPublic.check({ ...opportunity, author_id: ID }), false);
  const { area: _area, ...without } = opportunity;
  assert.equal(opportunityPublic.check(without), false);
  assert.equal(opportunityPublic.check({ ...opportunity, is_highlighted: 'no' }), false);
  assert.equal(opportunityPublic.check({ ...opportunity, owner: { kind: 'personal', author_id: ID } }), false);
  const shape = object({ rows: list(nullable(text(3)), 2) });
  assert.ok(shape.check({ rows: ['a', null] }));
  assert.equal(shape.check({ rows: ['a', 'b', 'c'] }), false);
});

test('un enlace ajeno nunca introduce un esquema ejecutable', () => {
  for (const url of ['javascript:alert(1)', 'data:text/html,x', '//ajeno.example', 'https://ajeno.example/']) {
    assert.equal(visibleContact.check({ kind: 'telegram', value: '@x', label: null, external_url: url }), false, url);
  }
  assert.equal(webUrl.check('javascript:alert(1)'), false);
  assert.ok(webUrl.check('https://example.org/taller'));
});

test('una respuesta con forma o estado inesperado no llega a la pantalla', async () => {
  const answer = (status: number, data: unknown) => createBusinessApi({ requestResult: async () => ({ status, data }) } as unknown as ApiClient);
  assert.equal((await answer(200, opportunity).get('opportunities/x/', opportunityPublic)).title, 'Título');
  for (const client of [answer(200, { ...opportunity, email: 'x' }), answer(201, opportunity)]) {
    await assert.rejects(client.get('opportunities/x/', opportunityPublic), (error: unknown) => error instanceof ApiClientError && error.kind === 'invalid-response');
  }
});

test('los filtros vacíos no se envían y el contexto de entidad se conserva', async () => {
  let seen: unknown;
  const client = createBusinessApi({ requestResult: async (_path: string, options: unknown) => { seen = options; return { status: 200, data: { count: 0, page: 1, page_size: 20, results: [] } }; } } as unknown as ApiClient);
  await client.list('directory/profiles/', text(), { query: { q: '', researcher: undefined, page: 1 }, organizationId: ID });
  assert.deepEqual(seen, { query: { page: 1 }, organizationId: ID });
});

test('fechas y montos se muestran sin desplazarse ni perder precisión', () => {
  assert.equal(day('2027-06-10'), '10 de junio de 2027');
  assert.equal(lastDay('2027-01-28T04:00:00Z'), '27 de enero de 2027');
  const funding = { currency_code: 'CUP', coverage: 'project', payment_kind: 'one_off', payment_detail: null } as const;
  assert.equal(amount({ ...funding, estimated_amount: '9007199254740993.10' }), '9\u00a0007\u00a0199\u00a0254\u00a0740\u00a0993,10 CUP');
  assert.equal(amount({ ...funding, estimated_amount: '400.00' }), '400 CUP');
  assert.equal(summary('uno dos tres', 6), 'uno…');
});

test('una medida solo restringe lo elegido y una advertencia no bloquea', () => {
  const draft = { ...emptyMeasure(), kind: 'ban' as const, codes: ['opportunities.publish'] };
  assert.deepEqual(measureBody(draft, ID, Date.parse('2026-12-27T00:00:00Z')), { kind: 'ban', account_id: ID, note: null, ends_at: '2027-01-03T00:00:00.000Z', restrictions: [{ capability_code: 'opportunities.publish', context_kind: 'both' }] });
  assert.equal(measureBody({ ...draft, days: '0' }, ID).ends_at, null);
  assert.deepEqual(Object.keys(measureBody({ ...draft, kind: 'warning' }, ID)), ['kind', 'account_id', 'note']);
  assert.ok(measureProblems({ ...draft, codes: [] }, ID).codes);
  assert.ok(measureProblems(draft, '').measure);
});

test('los errores se explican sin mostrar detalles internos', () => {
  assert.match(describe(new Error('detalle interno')).message, /Inténtalo de nuevo/);
  assert.deepEqual(fieldErrors(new Error('x')), {});
});

test('el contexto personal y el de entidad tienen rutas distintas', () => {
  assert.deepEqual(managedPaths('opportunities'), { api: 'me/opportunities/', page: '/mis-oportunidades' });
  assert.equal(managedPaths('publications', ID).api, `organizations/${ID}/publications/`);
  const router = createAppRouter(createMemoryHistory());
  assert.equal(router.resolve(`/mis-oportunidades/${ID}`).name, 'personal-opportunity');
  assert.equal(router.resolve('/mis-oportunidades/nueva').name, 'personal-opportunity-new');
  assert.equal(router.resolve(`/organizaciones/${ID}/oportunidades/${ID}`).name, 'organization-opportunity');
  assert.equal(router.resolve('/oportunidades/no-es-un-id').name, 'not-found');
});
