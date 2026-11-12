import { createSSRApp, h } from 'vue';
import type { Component } from 'vue';
import { renderToString } from 'vue/server-renderer';
import { createMemoryHistory, createRouter } from 'vue-router';
import IdentityScreen from '../src/features/identity/IdentityScreen.vue';
import { identityScreens } from '../src/features/identity/presentation.ts';
import AccountView from '../src/features/identity/AccountView.vue';
import { createAppRouter } from '../src/router.ts';
import { createPrivateLinks } from '../src/features/identity/private-links.ts';
import { createIdentitySession } from '../src/features/identity/session.ts';
import { createApiClient } from '../src/api/client.ts';
import { identityContext } from '../src/features/identity/context.ts';

export async function renderIdentity(props: Record<string, unknown>) {
  const router = createRouter({ history: createMemoryHistory(), routes: [
    ...identityScreens.map(screen => ({ path: screen.path, component: { render: () => null } })),
    { path: '/', component: { render: () => null } },
  ] });
  await router.push('/');
  return renderToString(createSSRApp({ render: () => h(IdentityScreen as Component, props) }).use(router));
}

export async function inspectIdentityRoute(path: string) {
  const links = createPrivateLinks();
  const router = createAppRouter(createMemoryHistory(), links);
  if (path.startsWith('/confirmar-correo#')) await router.push('/confirmar-correo');
  await router.push(path);
  return { fullPath: router.currentRoute.value.fullPath, name: router.currentRoute.value.name, confirmation: links.read('confirm-email'), reset: links.read('reset-password') };
}

export async function renderAccount(account: unknown, access: unknown) {
  const id = '11111111-1111-4111-8111-111111111111';
  const client = createApiClient(async url => new Response(JSON.stringify(url.endsWith('me/') ? account : access), { status: 200, headers: { 'X-Request-ID': id, 'Content-Type': 'application/json' } }));
  const links = createPrivateLinks();
  const session = createIdentitySession(client, links.clear);
  await session.refresh();
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:pathMatch(.*)*', component: { render: () => null } }] });
  await router.push('/mi-cuenta');
  return renderToString(createSSRApp({ render: () => h(AccountView) }).use(router).provide(identityContext, { session, links }));
}
