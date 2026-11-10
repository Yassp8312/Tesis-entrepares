import { createSSRApp, h } from 'vue';
import type { Component } from 'vue';
import { renderToString } from 'vue/server-renderer';
import { createMemoryHistory, createRouter } from 'vue-router';
import IdentityScreen from '../src/features/identity/IdentityScreen.vue';
import { identityScreens } from '../src/features/identity/presentation.ts';

export async function renderIdentity(props: Record<string, unknown>) {
  const router = createRouter({ history: createMemoryHistory(), routes: [
    ...identityScreens.map(screen => ({ path: screen.path, component: { render: () => null } })),
    { path: '/', component: { render: () => null } },
  ] });
  await router.push('/');
  return renderToString(createSSRApp({ render: () => h(IdentityScreen as Component, props) }).use(router));
}
