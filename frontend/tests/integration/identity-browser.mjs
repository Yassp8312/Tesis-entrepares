// Revisión opcional del build real. Reutiliza Playwright/Chrome del entorno,
// con un perfil temporal aislado; no añade paquetes al producto.
import assert from 'node:assert/strict';
import { mkdir, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

let stage = 'input';
let browser;
let page;
let source;
const shots = [];
const layouts = [];
const pageErrors = [];
try {
  let input = ''; for await (const chunk of process.stdin) input += chunk;
  source = JSON.parse(input);
  assert.equal(new URL(source.origin).hostname, 'localhost');
  await mkdir(source.output, { recursive: true });
  const { chromium } = await import(pathToFileURL(process.env.ENTREPARES_PLAYWRIGHT_PACKAGE).href);
  stage = 'launch';
  browser = await chromium.launch({ executablePath: process.env.ENTREPARES_CHROMIUM_EXECUTABLE, headless: true, chromiumSandbox: true });
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, serviceWorkers: 'block' });
  await context.route('**/*', route => new URL(route.request().url()).origin === source.origin ? route.continue() : route.abort());
  page = await context.newPage(); page.setDefaultTimeout(15000);
  page.on('pageerror', error => pageErrors.push(error.name));
  let consumes = 0;
  page.on('request', request => { if (request.method() === 'POST' && request.url().includes('/consume/')) consumes++; });
  async function goto(path) { await page.goto(source.origin + path); await page.locator('main h1').waitFor(); }
  async function shot(name) { await page.screenshot({ path: join(source.output, name + '.png'), fullPage: true }); shots.push(name + '.png'); }
  async function layout(name, width) {
    await page.setViewportSize({ width, height: 900 });
    const actual = await page.evaluate(() => ({ width: innerWidth, scroll: document.documentElement.scrollWidth }));
    assert.ok(actual.scroll <= actual.width, 'Horizontal overflow'); layouts.push({ name, ...actual });
  }
  stage = 'registration'; await goto('/registro');
  await page.locator('[name=email]').fill('browser-new-synthetic@example.invalid');
  await page.locator('[name=password]').fill(source.password);
  await page.locator('[name=repeat_password]').fill('distinta');
  await page.getByRole('button', { name: 'Crear mi cuenta', exact: true }).click();
  await page.getByText('Las contraseñas deben coincidir.').waitFor();
  assert.equal(await page.locator('[name=repeat_password]').evaluate(element => document.activeElement === element), true);
  await page.locator('[name=repeat_password]').fill(source.password);
  await page.getByRole('button', { name: 'Crear mi cuenta', exact: true }).click();
  await page.getByRole('heading', { name: 'Solicitud recibida', exact: true }).waitFor();
  assert.equal(await page.locator('form').count(), 0); await shot('registro-aceptado-1280');
  stage = 'login-error'; await goto('/entrar');
  await page.locator('[name=email]').fill(source.email); await page.locator('[name=password]').fill('incorrecta-sintetica');
  await page.getByRole('button', { name: 'Entrar a Entrepares', exact: true }).click();
  await page.getByText('Revisa tus datos de acceso', { exact: true }).waitFor();
  await shot('acceso-rechazado-1280');
  stage = 'confirmation-link'; await goto('/confirmar-correo#token=invalid-synthetic-link');
  await page.getByRole('button', { name: 'Confirmar mi correo', exact: true }).waitFor();
  assert.equal(new URL(page.url()).hash, ''); assert.equal(consumes, 0);
  await page.getByRole('button', { name: 'Confirmar mi correo', exact: true }).click();
  await page.getByRole('heading', { name: 'Este enlace ya no está disponible', exact: true }).waitFor();
  stage = 'replacement-confirmation-link';
  // Otro fragmento en el mismo documento debe limpiar también la URL aunque
  // su destino saneado coincida con la ruta que ya estaba publicada.
  await page.evaluate(token => { location.hash = '#token=' + encodeURIComponent(token); }, source.confirmation);
  await page.getByRole('button', { name: 'Confirmar mi correo', exact: true }).waitFor();
  await page.waitForURL(source.origin + '/confirmar-correo');
  assert.equal(consumes, 1);
  assert.equal((await page.content()).includes(source.confirmation), false);
  await page.getByRole('button', { name: 'Confirmar mi correo', exact: true }).click();
  await page.getByRole('heading', { name: 'Correo confirmado', exact: true }).waitFor();
  assert.equal(consumes, 2);
  stage = 'reset-link'; await goto('/nueva-contrasena#token=' + encodeURIComponent(source.reset));
  await page.getByRole('button', { name: 'Guardar nueva contraseña', exact: true }).waitFor();
  assert.equal(new URL(page.url()).hash, ''); assert.equal(consumes, 2);
  assert.equal((await page.content()).includes(source.reset), false);
  await page.locator('[name=new_password]').fill(source.newPassword); await page.locator('[name=repeat_password]').fill(source.newPassword);
  await page.getByRole('button', { name: 'Guardar nueva contraseña', exact: true }).click();
  await page.getByRole('heading', { name: 'Contraseña actualizada', exact: true }).waitFor();
  stage = 'login-and-account'; await goto('/entrar');
  await page.locator('[name=email]').fill(source.email); await page.locator('[name=password]').fill(source.newPassword);
  await page.getByRole('button', { name: 'Entrar a Entrepares', exact: true }).click();
  await page.getByRole('heading', { name: 'Has iniciado sesión', exact: true }).waitFor();
  await goto('/mi-cuenta'); await page.getByText(source.email, { exact: true }).waitFor();
  await page.getByText('Sin respaldo todavía', { exact: true }).waitFor();
  await page.getByText('No tienes representaciones vigentes.', { exact: true }).waitFor();
  await layout('cuenta', 1280); await shot('cuenta-1280');
  stage = 'account-switch'; await goto('/entrar');
  await page.locator('[name=email]').fill('browser-new-synthetic@example.invalid'); await page.locator('[name=password]').fill(source.password);
  await page.getByRole('button', { name: 'Entrar a Entrepares', exact: true }).click();
  await page.getByRole('heading', { name: 'Has iniciado sesión', exact: true }).waitFor();
  await goto('/mi-cuenta'); await page.getByText('browser-new-synthetic@example.invalid', { exact: true }).waitFor();
  assert.equal((await page.locator('main').innerText()).includes(source.email), false);
  await page.getByRole('button', { name: 'Solicitar confirmación de correo', exact: true }).click();
  await page.getByText('Solicitud recibida', { exact: true }).waitFor();
  stage = 'reset-request'; await goto('/recuperar-acceso');
  await page.locator('[name=email]').fill(source.email); await page.getByRole('button', { name: 'Solicitar enlace', exact: true }).click();
  await page.getByRole('heading', { name: 'Solicitud recibida', exact: true }).waitFor();
  stage = 'manual-recovery'; await goto('/recuperacion-sin-correo');
  await page.locator('[name=claimed_email]').fill(source.email); await page.locator('[name=reply_contact]').fill('reply-browser-synthetic@example.invalid');
  await page.locator('[name=statement]').fill('Solicitud sintética para comprobar el formulario.');
  await page.getByRole('button', { name: 'Solicitar revisión', exact: true }).click();
  await page.getByRole('heading', { name: 'Solicitud recibida', exact: true }).waitFor();
  stage = 'mobile'; await goto('/registro'); await layout('registro', 390); await shot('registro-390');
  await layout('registro', 320); await shot('registro-320');
  await page.getByRole('button', { name: 'Abrir menú', exact: true }).click();
  await page.getByRole('navigation', { name: 'Navegación principal' }).getByRole('link', { name: 'Mi cuenta', exact: true }).click();
  await page.getByText('browser-new-synthetic@example.invalid', { exact: true }).waitFor();
  await layout('cuenta', 320); await shot('cuenta-320');
  stage = 'logout'; await page.getByRole('button', { name: 'Cerrar sesión', exact: true }).click();
  await page.getByRole('heading', { name: 'No hay una sesión iniciada', exact: true }).waitFor();
  assert.equal((await page.locator('main').innerText()).includes('browser-new-synthetic@example.invalid'), false);
  await page.reload(); await page.getByRole('heading', { name: 'No hay una sesión iniciada', exact: true }).waitFor();
  stage = 'storage';
  assert.deepEqual(await page.evaluate(() => ({ local: localStorage.length, session: sessionStorage.length })), { local: 0, session: 0 });
  assert.equal(pageErrors.length, 0);
  const report = { ok: true, browser: browser.version(), screenshots: shots, layouts, javascriptErrors: pageErrors, checks: ['register', 'local-validation-focus', 'rejected-login', 'explicit-links', 'private-url-and-dom', 'reset', 'login', 'account', 'account-switch', 'confirmation-request', 'reset-request', 'manual-recovery', 'mobile-menu', 'logout-and-reload', 'no-web-storage'] };
  await writeFile(join(source.output, 'informe.json'), JSON.stringify(report, null, 2) + '\n');
  process.stdout.write(JSON.stringify({ ok: true, checks: report.checks.length, screenshots: shots.length }));
} catch (error) {
  if (page && source) { try { await page.screenshot({ path: join(source.output, 'fallo.png'), fullPage: true }); } catch {} }
  process.stdout.write(JSON.stringify({ ok: false, stage, errorType: error instanceof Error ? error.name : 'Unknown' }));
  process.exitCode = 1;
} finally { await browser?.close(); }
