import assert from 'node:assert/strict';
import test from 'node:test';
import { createMemoryHistory } from 'vue-router';
import { createAppRouter } from '../src/router.ts';
import { frontendConfig, apiTarget } from '../vite.config.ts';

test('el router resuelve inicio, presentación, anclas y una página inexistente', () => {
  const router = createAppRouter(createMemoryHistory());
  assert.equal(router.resolve('/').name, 'home');
  assert.equal(router.resolve('/acerca-de#personas').name, 'about');
  assert.equal(router.resolve('/acerca-de#personas').hash, '#personas');
  assert.equal(router.resolve('/no-existe').name, 'not-found');
});

test('los recorridos conectados de identidad y cuenta se publican con alias de los correos', () => {
  const router = createAppRouter(createMemoryHistory());
  for (const path of ['/registro', '/entrar', '/confirmar-correo', '/recuperar-acceso', '/restablecer-contrasena', '/recuperacion-sin-correo']) {
    assert.match(String(router.resolve(path).name), /^identity-/);
  }
  assert.equal(router.resolve('/nueva-contrasena').name, 'identity-reset-password');
  assert.equal(router.resolve('/mi-cuenta').name, 'account');
});

test('el proxy es local, mantiene el origen y excluye espacios del servidor del fallback Vue', () => {
  const options = frontendConfig('serve');
  assert.equal(options.envDir, false);
  assert.deepEqual(options.envPrefix, []);
  assert.equal(options.server?.host, '127.0.0.1');
  const [pattern, proxy] = Object.entries(options.server!.proxy!)[0];
  const matcher = new RegExp(pattern);
  for (const route of ['/api', '/api/v1/x/', '/admin/', '/static/x.css']) assert.ok(matcher.test(route));
  assert.equal(matcher.test('/apiary'), false);
  assert.equal((proxy as { changeOrigin: boolean }).changeOrigin, false);
});

test('la compilación usa el espacio estático y conserva la navegación de desarrollo en la raíz', () => {
  assert.equal(frontendConfig('serve').base, '/');
  assert.equal(frontendConfig('build').base, '/static/entrepares/');
  assert.equal(frontendConfig('build').build?.manifest, true);
});

for (const input of ['https://ajeno.example', 'http://user:secret@127.0.0.1:8000', 'file:///tmp/x', 'http://127.0.0.1/x', 'http://127.0.0.1/?token=x', 'inválido']) {
  test(`configuración del proxy rechaza destino no permitido: ${input.split('@').at(-1)}`, () => {
    assert.throws(() => apiTarget(input));
  });
}
