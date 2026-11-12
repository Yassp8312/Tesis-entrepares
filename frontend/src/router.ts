import { createRouter, createWebHistory } from 'vue-router';
import type { RouterHistory, RouteRecordRaw } from 'vue-router';
import { identityScreens } from './features/identity/presentation.ts';
import { createPrivateLinks, linkFlow } from './features/identity/private-links.ts';
import type { PrivateLinks } from './features/identity/private-links.ts';

export const routes: RouteRecordRaw[] = [
  { path: '/', name: 'home', component: () => import('./features/home/HomeView.vue'), meta: { title: 'Personas y proyectos para colaborar' } },
  { path: '/acerca-de', name: 'about', component: () => import('./features/home/AboutView.vue'), meta: { title: 'La idea detrás de Entrepares' } },
  ...identityScreens.map(screen => ({ path: screen.path, name: screen.name, component: () => import('./features/identity/IdentityView.vue'), props: { flow: screen.flow }, meta: { title: screen.title }, ...(screen.flow === 'reset-password' ? { alias: '/nueva-contrasena' } : {}) })),
  { path: '/mi-cuenta', name: 'account', component: () => import('./features/identity/AccountView.vue'), meta: { title: 'Mi cuenta' } },
  { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('./features/home/NotFoundView.vue'), meta: { title: 'Página no encontrada' } },
];

export function createAppRouter(history: RouterHistory = createWebHistory(), links: PrivateLinks = createPrivateLinks()) {
  const router = createRouter({
    history, routes,
    scrollBehavior(to, _from, saved) {
      if (saved) return saved;
      return /^#[A-Za-z0-9_-]+$/.test(to.hash) ? { el: to.hash, top: 24 } : { top: 0 };
    },
  });
  router.beforeEach(to => {
    links.navigate(to.path);
    if (!linkFlow(to.path)) return;
    if (to.hash && to.hash !== '#contenido') {
      links.capture(to.path, to.hash);
      return { path: to.path, replace: true, force: true };
    }
    if (Object.keys(to.query).length) { links.clear(); return { path: to.path, hash: to.hash, replace: true, force: true }; }
  });
  router.afterEach((to) => {
    if (typeof document !== 'undefined') document.title = `${to.meta.title} · Entrepares`;
  });
  return router;
}
