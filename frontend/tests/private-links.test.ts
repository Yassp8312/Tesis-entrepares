import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createPrivateLinks } from '../src/features/identity/private-links.ts';

for (const path of ['/confirmar-correo', '/restablecer-contrasena', '/nueva-contrasena']) {
  test(`enlace ${path}: se retira antes del router, conserva estado de historial y nunca acepta query`, () => {
    const links = createPrivateLinks(); const calls: unknown[][] = [];
    const history = { state: { preserved: true }, replaceState: (...args: unknown[]) => { calls.push(args); } };
    links.scrubInitial({ pathname: path, search: '?token=ignorado', hash: '#token=private%3Atoken%2Bexact' }, history);
    assert.deepEqual(calls, [[history.state, '', path]]);
    assert.equal(links.read(path === '/confirmar-correo' ? 'confirm-email' : 'reset-password'), 'private:token+exact');
    assert.doesNotMatch(JSON.stringify(links), /private:token|token\+exact/);
    links.clear(); assert.equal(links.read('confirm-email'), null); assert.equal(links.read('reset-password'), null);
  });
}
for (const fragment of ['#token=', '#token=a&token=b', '#other=a', '#token=a&other=b', '#token=' + 'x'.repeat(4097), '#token=%0Asecret']) {
  test(`fragmento ajeno o ambiguo no se conserva: ${fragment.slice(0, 22)}`, () => {
    const links = createPrivateLinks(); links.capture('/confirmar-correo', fragment); assert.equal(links.read('confirm-email'), null);
  });
}
test('query sin fragmento se limpia y no autoriza consumo', () => {
  const links = createPrivateLinks(); let clean = '';
  links.scrubInitial({ pathname: '/confirmar-correo', search: '?token=private', hash: '' }, { state: null, replaceState: (_s, _t, url) => { clean = String(url); } });
  assert.equal(clean, '/confirmar-correo'); assert.equal(links.read('confirm-email'), null);
});
test('las variantes con barra final o mayúsculas también retiran el fragmento privado', () => {
  for (const pathname of ['/confirmar-correo/', '/Confirmar-Correo', '/NUEVA-CONTRASENA/']) {
    const links = createPrivateLinks(); let clean = '';
    links.scrubInitial({ pathname, search: '', hash: '#token=private' }, { state: null, replaceState: (_s, _t, url) => { clean = String(url); } });
    assert.equal(clean, pathname); assert.equal(links.read(pathname.toLowerCase().includes('confirmar') ? 'confirm-email' : 'reset-password'), 'private');
  }
});
test('fallo al retirar la URL descarta el token en vez de conservarlo para enviar', () => {
  const links = createPrivateLinks();
  links.scrubInitial({ pathname: '/confirmar-correo', search: '', hash: '#token=private' }, { state: null, replaceState: () => { throw new Error('Fallo sintético'); } });
  assert.equal(links.read('confirm-email'), null);
});
test('cambiar de finalidad o salir de la pantalla descarta el enlace y conserva el ancla de accesibilidad', () => {
  const links = createPrivateLinks(); links.capture('/confirmar-correo', '#token=private');
  links.navigate('/confirmar-correo'); assert.equal(links.read('confirm-email'), 'private');
  links.navigate('/nueva-contrasena'); assert.equal(links.read('confirm-email'), null);
  let replacements = 0;
  links.scrubInitial({ pathname: '/confirmar-correo', search: '', hash: '#contenido' }, { state: null, replaceState: () => { replacements++; } });
  assert.equal(replacements, 0);
});
