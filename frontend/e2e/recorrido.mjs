/**
 * Recorrido completo en navegador sobre la demostración local (`seed_demo`).
 * No forma parte de las dependencias del proyecto: usa un Playwright instalado aparte.
 *   DEMO_PASSWORD=… node frontend/e2e/recorrido.mjs [carpeta-de-capturas]
 * Deja datos ficticios nuevos en la base de desarrollo; nunca se ejecuta contra producción.
 */
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
const { chromium } = createRequire(process.env.PLAYWRIGHT_FROM ?? import.meta.url)('playwright');

const BASE = process.env.BASE_URL ?? 'http://127.0.0.1:8000';
assert.match(BASE, /^http:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/, 'Solo se permite un servidor local.');
const PASSWORD = process.env.DEMO_PASSWORD;
assert.ok(PASSWORD, 'Falta DEMO_PASSWORD.');
const SHOTS = process.argv[2];
const mark = Date.now().toString(36);
const problems = [];
const browser = await chromium.launch();

async function open(viewport = { width: 1280, height: 860 }) {
  const context = await browser.newContext({ viewport, locale: 'es-CU' });
  const page = await context.newPage();
  page.setDefaultTimeout(12_000);
  page.on('pageerror', error => problems.push(`${page.url()} · ${error.message}`));
  page.on('console', message => { if (['error', 'warning'].includes(message.type()) && !/status of 40[0-9]/.test(message.text())) problems.push(`${page.url()} · ${message.text()}`); });
  page.on('response', response => { if (response.status() >= 500) problems.push(`${response.status()} ${response.url()}`); });
  page.shot = async name => {
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    if (wide > 0) problems.push(`${name}: desborda ${wide}px en horizontal`);
    const audit = await page.evaluate(() => {
      const found = []; const ids = [...document.querySelectorAll('[id]')].map(node => node.id);
      if (new Set(ids).size !== ids.length) found.push('identificadores repetidos');
      if (document.querySelectorAll('h1').length !== 1) found.push(`${document.querySelectorAll('h1').length} encabezados principales`);
      for (const node of document.querySelectorAll('input,select,textarea')) if (!node.labels?.length && !node.getAttribute('aria-label')) found.push('control sin etiqueta');
      for (const node of document.querySelectorAll('a,button')) if (!(node.textContent.trim() || node.getAttribute('aria-label') || node.querySelector('img[alt]:not([alt=""])'))) found.push('acción sin nombre');
      return found;
    });
    for (const item of audit) problems.push(`${name}: ${item}`);
  };
  page.go = async path => { await page.goto(BASE + path); await page.waitForLoadState('networkidle'); };
  page.step = name => console.log('✓', name);
  return page;
}
async function login(who, viewport) {
  const page = await open(viewport);
  await page.go('/entrar');
  await page.getByLabel(/correo/i).first().fill(`${who}@demo.entrepares.test`);
  await page.locator('input[type=password]').fill(PASSWORD);
  await page.getByRole('button', { name: /^entrar/i }).click();
  await page.locator('a[href="/mi-espacio"]').first().waitFor({ state: 'attached' });
  return page;
}
const field = (page, name) => page.getByLabel(name, { exact: false }).first();
const button = (page, name) => page.getByRole('button', { name, exact: true });
const said = (page, text) => page.getByText(text).first().waitFor();

try {
  // Visitante
  const guest = await open();
  await guest.go('/'); await guest.shot('01-inicio');
  await guest.go('/acerca-de'); await guest.shot('02-idea');
  await guest.go('/oportunidades'); await said(guest, 'Visualización de datos ambientales'); await guest.shot('03-oportunidades');
  await field(guest, 'Buscar').fill('refrigerador'); await button(guest, 'Buscar oportunidades').click();
  await guest.getByRole('link', { name: 'Registro de temperatura para farmacias', exact: true }).click();
  await said(guest, 'Información para decidir'.toUpperCase()); await guest.waitForLoadState('networkidle'); await guest.shot('04-oportunidad');
  await guest.go('/novedades'); await guest.shot('05-novedades');
  await guest.getByRole('link', { name: 'Encuentro de tecnología y salud', exact: true }).click(); await said(guest, 'CUÁNDO Y DÓNDE'); await guest.shot('06-evento');
  await guest.go('/perfiles'); await said(guest, 'Entra para continuar'); await guest.shot('07-perfiles-anonimo');
  await guest.go('/oportunidades/00000000-0000-4000-8000-000000000000'); await said(guest, 'No encontramos este contenido');
  await guest.go('/oportunidades/no-es-un-id'); await said(guest, 'PÁGINA NO ENCONTRADA');
  guest.step('visitante consulta oportunidades, novedades y no accede a la bolsa');

  // Persona verificada
  const ana = await login('ana');
  await ana.go('/mi-espacio'); await said(ana, 'Hola, Ana.'); await ana.shot('08-mi-espacio');
  await ana.go('/perfiles'); await said(ana, 'Daniel Vega'); await ana.shot('09-bolsa');
  await field(ana, 'Nombre, disciplina o interés').fill('energías'); await button(ana, 'Buscar perfiles').click();
  await said(ana, '1 perfil'); await ana.getByRole('link', { name: 'Luis Ferrer', exact: true }).click(); await said(ana, 'Formación declarada'); await ana.shot('10-perfil');
  ana.step('búsqueda por interés y perfil con contacto');
  await ana.go('/mi-perfil'); await said(ana, 'Sobre ti');
  await field(ana, 'Presentación').fill(`Trabajo con datos de salud. ${mark}`);
  // Un cambio de ventana vuelve a comprobar la sesión: lo escrito no puede perderse.
  await ana.evaluate(() => window.dispatchEvent(new Event('focus'))); await ana.waitForTimeout(700);
  assert.match(await field(ana, 'Presentación').inputValue(), new RegExp(mark), 'El formulario perdió lo escrito.');
  await field(ana, 'Años de experiencia').fill('2,5');
  await button(ana, 'Añadir otra formación').click();
  await ana.getByRole('combobox', { name: /Carrera o disciplina/ }).last().fill(`Estadística ${mark}`);
  await ana.getByRole('button', { name: `Añadir «Estadística ${mark}»` }).click();
  await ana.getByRole('combobox', { name: /Institución/ }).last().fill('Univ'); await ana.locator('.picker-options:visible [role=option]').first().click();
  await ana.getByRole('combobox', { name: /Condición/ }).last().selectOption('graduate');
  await button(ana, 'Guardar mi perfil').click(); await said(ana, 'Perfil guardado'); await ana.shot('11-mi-perfil');
  ana.step('perfil editado con disciplina nueva y sin perder datos al cambiar de ventana');

  await ana.go('/mis-oportunidades/nueva');
  await button(ana, 'Publicar oportunidad').click(); await said(ana, 'Revisa los datos');
  await field(ana, 'Título').fill(`Análisis de encuestas ${mark}`); await field(ana, 'Qué quieres hacer').fill('Tenemos respuestas y falta análisis cualitativo.');
  await field(ana, 'Área').fill('Ciencias sociales'); await field(ana, 'Necesidad 1').fill('Sociología');
  await ana.getByLabel('Esta oportunidad tiene financiación').check(); await field(ana, 'Monto estimado').fill('1500,5');
  await field(ana, 'Responsable de contacto').fill('Ana Torres'); await field(ana, 'Dato de contacto').fill('ana@example.org');
  await ana.getByLabel('Entiendo que cualquier visitante').check(); await ana.shot('12-nueva-oportunidad');
  await button(ana, 'Publicar oportunidad').click(); await said(ana, 'GESTIONAR OPORTUNIDAD');
  const opportunity = ana.url().split('/').pop(); assert.match(opportunity, /^[0-9a-f-]{36}$/);
  await button(ana, 'Editar').click(); await field(ana, 'Título').fill(`Análisis de encuestas y entrevistas ${mark}`); await button(ana, 'Guardar cambios').click(); await said(ana, 'Cambios guardados');
  await button(ana, 'Extender un mes').click(); await ana.getByRole('dialog').getByRole('button', { name: 'Extender un mes' }).click(); await said(ana, 'La vigencia se extendió');
  await button(ana, 'Cerrar').click(); await ana.getByRole('dialog').getByRole('button', { name: 'Cerrar oportunidad' }).click(); await said(ana, 'La oportunidad se cerró.');
  await guest.go(`/oportunidades/${opportunity}`); await said(guest, 'No encontramos este contenido');
  await button(ana, 'Reactivar').click(); await ana.getByRole('dialog').getByRole('button', { name: 'Reactivar' }).click(); await said(ana, 'vuelve a estar abierta'); await ana.shot('13-gestion-oportunidad');
  await guest.go(`/oportunidades/${opportunity}`); await said(guest, 'Sociología');
  await ana.go('/mis-oportunidades'); await ana.shot('14-mis-oportunidades');
  ana.step('oportunidad publicada, editada, extendida, cerrada y reactivada');

  await ana.go('/mis-novedades/nueva'); await field(ana, 'Tipo').selectOption('event'); await field(ana, 'Título').fill(`Taller de datos ${mark}`); await field(ana, 'Contenido').fill('Dos horas para analizar datos reales.');
  await field(ana, 'Fecha').fill('2027-06-10'); await field(ana, 'Hora de Cuba').fill('15:30'); await field(ana, 'Enlace de participación').fill('https://example.org/taller'); await button(ana, 'Publicar').click(); await said(ana, 'Indica el lugar del evento.'); await field(ana, 'Lugar').fill('Aula 3'); await ana.shot('15-nuevo-evento');
  await button(ana, 'Publicar').click(); await said(ana, 'GESTIONAR PUBLICACIÓN'); const publication = ana.url().split('/').pop();
  await guest.go(`/novedades/${publication}`); await said(guest, '10 de junio de 2027, 15:30');
  await button(ana, 'Retirar').click(); await ana.getByRole('dialog').getByRole('button', { name: 'Retirar publicación' }).click(); await said(ana, 'Publicación retirada');
  ana.step('evento publicado y retirado');

  // Entidad
  const clara = await login('clara');
  await clara.go('/mis-organizaciones'); await said(clara, 'Taller Faro (entidad ficticia)'); await clara.shot('16-organizaciones');
  await clara.getByRole('link', { name: 'Gestionar', exact: true }).first().click(); await said(clara, 'Representantes'); await clara.waitForLoadState('networkidle');
  await said(clara, 'Vigente');
  if (await clara.getByText('Vigente', { exact: true }).count() < 2) {
    await field(clara, 'Añadir representante').fill('Daniel'); await button(clara, 'Buscar').click(); await clara.getByRole('button', { name: /Daniel Vega/ }).click(); await button(clara, 'Añadir').click(); await said(clara, 'Representante añadido');
  }
  await clara.shot('17-gestion-organizacion');
  await clara.getByRole('link', { name: 'Novedades', exact: true }).last().click(); await said(clara, 'NOVEDADES DE LA ORGANIZACIÓN'); await clara.waitForLoadState('networkidle'); await clara.shot('18-novedades-entidad');
  clara.step('entidad gestionada con contexto explícito y otra representación');

  // Reporte, moderación, medida y revisión
  await clara.go(`/oportunidades/${opportunity}`); await button(clara, 'Reportar este contenido').click(); await clara.getByRole('dialog').getByLabel(/Motivo/).fill(`El presupuesto no es real ${mark}`); await clara.shot('19-reportar'); await clara.getByRole('dialog').getByRole('button', { name: 'Enviar reporte' }).click(); await said(clara, 'Reporte recibido');
  const admin = await login('admin');
  await admin.go('/gestion'); await admin.shot('20-gestion');
  await admin.go('/gestion/reportes'); await said(admin, mark);
  await admin.getByRole('listitem').filter({ hasText: mark }).getByRole('button', { name: 'Resolver' }).click(); await said(admin, 'Obtenida del historial').catch(() => {});
  await field(admin, 'Resultado').selectOption('violation'); await field(admin, 'Motivo').fill('Datos engañosos.'); await field(admin, 'Qué hacer con el contenido').selectOption('hide');
  await said(admin, 'Obtenida del historial'); await admin.getByLabel('Medida', { exact: false }).last().selectOption('ban'); await admin.getByLabel('Publicar oportunidades').check(); await admin.shot('21-resolver-reporte');
  await button(admin, 'Registrar decisión').click(); await said(admin, 'El reporte quedó resuelto.');
  await guest.go(`/oportunidades/${opportunity}`); await said(guest, 'No encontramos este contenido');
  await ana.go('/mis-avisos'); await said(ana, 'Bloqueo de acciones'); await ana.getByRole('button', { name: 'Pedir una revisión' }).first().click(); await ana.getByRole('dialog').getByLabel(/Tu explicación/).fill(`El presupuesto está documentado ${mark}`); await ana.getByRole('dialog').getByRole('button', { name: 'Enviar solicitud' }).click(); await said(ana, 'Revisión solicitada'); await ana.shot('22-avisos');
  await admin.go('/gestion/revisiones'); await admin.getByRole('listitem').filter({ hasText: mark }).getByRole('button', { name: 'Revisar' }).click(); await field(admin, 'Resultado').selectOption('revoked'); await field(admin, 'Motivo').fill('Presentó el respaldo.'); await button(admin, 'Registrar decisión').click(); await said(admin, 'Decisión registrada');
  await ana.go('/mis-avisos'); await said(ana, 'La medida se retiró');
  admin.step('reporte resuelto, contenido oculto, medida aplicada y retirada tras revisión');

  await admin.go('/gestion/ocultos'); await admin.getByRole('listitem').filter({ hasText: mark }).getByRole('button', { name: /Volver a mostrar/ }).click(); await admin.getByRole('dialog').getByLabel(/Motivo/).fill('Se ocultó por error.'); await admin.shot('22b-restaurar'); await admin.getByRole('dialog').getByRole('button', { name: 'Volver a mostrar' }).click(); await said(admin, 'Contenido restaurado');
  await guest.go(`/oportunidades/${opportunity}`); await said(guest, 'Sociología');
  admin.step('contenido oculto por error, visible otra vez');

  await admin.go('/oportunidades'); await admin.getByRole('link', { name: 'Material accesible para personas sordas', exact: true }).click(); await said(admin, 'Qué necesita el proyecto'); await admin.waitForLoadState('networkidle');
  if (await button(admin, 'Destacar').count()) { await button(admin, 'Destacar').click(); await said(admin, 'Destacada'); }
  for (const [slug, name] of [['destacados', '23-destacados'], ['historial', '24-historial'], ['organizaciones', '25-solicitudes'], ['dominios', '26-dominios'], ['ambitos', '27-ambitos'], ['recuperaciones', '28-recuperaciones'], ['delegaciones', '29-delegaciones']]) { await admin.go(`/gestion/${slug}`); assert.equal(await admin.getByText('No tienes acceso').count(), 0, slug); await admin.shot(name); }
  admin.step('secciones de administración');

  // Facultad y persona pendiente
  const faculty = await login('facultad');
  await faculty.go('/gestion/verificaciones'); const review = button(faculty, 'Revisar').first();
  if (await review.count()) { await review.click(); const dialog = faculty.getByRole('dialog'); await dialog.getByLabel(/Decisión/).selectOption('approved'); await dialog.getByLabel(/Motivo/).fill('Matrícula comprobada.'); await dialog.getByLabel(/Respaldo revisado/).fill('Consulta ficticia a secretaría.'); await faculty.shot('30-decidir-verificacion'); await dialog.getByRole('button', { name: 'Registrar decisión' }).click(); await said(faculty, 'Decisión registrada'); }
  await faculty.go('/gestion/investigadores'); await field(faculty, 'Persona').fill('Daniel'); await button(faculty, 'Buscar').click(); await said(faculty, /Daniel Vega|No puedes buscar por nombre/); await faculty.shot('31-investigadores');
  const award = faculty.getByRole('listitem').filter({ hasText: 'Vigente' }).first(); await award.getByRole('button', { name: 'Retirar distinción' }).click(); await faculty.getByRole('dialog').getByLabel(/Motivo/).fill('Se otorgó por error.'); await faculty.getByRole('dialog').getByRole('button', { name: 'Retirar' }).click(); await said(faculty, 'Distinción retirada'); await faculty.shot('31b-distinciones');
  await ana.go('/mi-perfil'); await said(ana, 'Sobre ti'); assert.equal(await ana.getByText(/^Investigación ·/).count(), 0);
  await field(faculty, 'Persona').fill(await ana.go('/mi-cuenta').then(() => ana.locator('.id-code').first().innerText())); await button(faculty, 'Buscar').click(); await field(faculty, 'Ámbito').selectOption({ label: 'Facultad de demostración · Facultad' }); await field(faculty, 'Qué quieres hacer').selectOption('award'); await field(faculty, 'Justificación').fill('Concedida de nuevo.'); await button(faculty, 'Enviar').click(); await said(faculty, 'Distinción concedida');
  faculty.step('distinción retirada y concedida de nuevo');
  await faculty.go('/gestion/delegaciones'); await faculty.shot('32-delegaciones-facultad');
  const luis = await login('luis'); await luis.go('/mi-verificacion'); await said(luis, 'Tu cuenta está verificada'); await luis.shot('33-verificacion');
  await luis.go('/gestion/reportes'); await said(luis, 'No tienes acceso');
  faculty.step('verificación aprobada y permisos separados');

  // Teléfono
  const phone = await login('ana', { width: 390, height: 844 });
  for (const [path, name] of [['/', 'm1'], ['/oportunidades', 'm2'], ['/perfiles', 'm3'], ['/mi-espacio', 'm4'], ['/mi-perfil', 'm5'], ['/mis-avisos', 'm6'], ['/novedades', 'm7']]) { await phone.go(path); await phone.shot(name); }
  await button(phone, 'Abrir menú').click(); await phone.getByRole('link', { name: 'Novedades', exact: true }).first().click(); await said(phone, 'NOVEDADES Y EVENTOS');
  phone.step('recorrido en pantalla de teléfono');
  const narrow = await open({ width: 320, height: 640 }); await narrow.go('/oportunidades'); await narrow.shot('m8');

  await ana.go('/mi-cuenta'); await button(ana, 'Cerrar sesión').click(); await said(ana, 'No hay una sesión iniciada');
  await ana.go('/mi-perfil'); await said(ana, 'Entra para continuar');
  const kept = await ana.evaluate(() => [localStorage.length, sessionStorage.length]); assert.deepEqual(kept, [0, 0], 'Quedaron datos en el almacenamiento del navegador.');
  ana.step('salida sin datos privados en el navegador');
} catch (error) { problems.push(error.stack ?? String(error)); for (const context of browser.contexts()) for (const page of context.pages()) if (SHOTS) await page.screenshot({ path: `${SHOTS}/fallo-${Math.random().toString(36).slice(2, 6)}.png` }).catch(() => {}); }
await browser.close();
if (problems.length) { console.error([...new Set(problems)].join('\n')); process.exit(1); }
console.log('Recorrido completo sin errores.');
