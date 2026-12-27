import { createRouter, createWebHistory } from 'vue-router';
import type { RouterHistory, RouteRecordRaw } from 'vue-router';
import { identityScreens } from './features/identity/presentation.ts';
import { createPrivateLinks, linkFlow } from './features/identity/private-links.ts';
import type { PrivateLinks } from './features/identity/private-links.ts';

/** Un identificador malformado cae en la página inexistente sin llegar al servidor. */
const ID = '[0-9a-fA-F-]{36}';

export const routes: RouteRecordRaw[] = [
  { path: '/', name: 'home', component: () => import('./features/home/HomeView.vue'), meta: { title: 'Personas y proyectos para colaborar' } },
  { path: '/acerca-de', name: 'about', component: () => import('./features/home/AboutView.vue'), meta: { title: 'La idea detrás de Entrepares' } },
  ...identityScreens.map(screen => ({ path: screen.path, name: screen.name, component: () => import('./features/identity/IdentityView.vue'), props: { flow: screen.flow }, meta: { title: screen.title }, ...(screen.flow === 'reset-password' ? { alias: '/nueva-contrasena' } : {}) })),
  { path: '/mi-cuenta', name: 'account', component: () => import('./features/identity/AccountView.vue'), meta: { title: 'Mi cuenta' } },
  { path: '/oportunidades', name: 'opportunities', component: () => import('./features/opportunities/OpportunitiesView.vue'), meta: { title: 'Oportunidades de colaboración' } },
  { path: `/oportunidades/:id(${ID})`, name: 'opportunity', component: () => import('./features/opportunities/OpportunityView.vue'), props: true, meta: { title: 'Oportunidad' } },
  { path: '/novedades', name: 'publications', component: () => import('./features/publications/PublicationsView.vue'), meta: { title: 'Novedades y eventos' } },
  { path: `/novedades/:id(${ID})`, name: 'publication', component: () => import('./features/publications/PublicationView.vue'), props: true, meta: { title: 'Publicación' } },
  { path: `/organizaciones/:id(${ID})`, name: 'organization', component: () => import('./features/organizations/OrganizationView.vue'), props: true, meta: { title: 'Organización' } },
  { path: '/perfiles', name: 'directory', component: () => import('./features/profiles/DirectoryView.vue'), meta: { title: 'Bolsa de perfiles' } },
  { path: `/perfiles/:id(${ID})`, name: 'profile', component: () => import('./features/profiles/ProfileView.vue'), props: true, meta: { title: 'Perfil' } },
  { path: '/mi-espacio', name: 'space', component: () => import('./features/space/SpaceView.vue'), meta: { title: 'Mi espacio' } },
  { path: '/mi-perfil', name: 'own-profile', component: () => import('./features/profiles/OwnProfileView.vue'), meta: { title: 'Mi perfil' } },
  { path: '/mi-verificacion', name: 'own-verification', component: () => import('./features/profiles/VerificationView.vue'), meta: { title: 'Verificación personal' } },
  { path: '/mis-organizaciones', name: 'own-organizations', component: () => import('./features/organizations/OwnOrganizationsView.vue'), meta: { title: 'Mis organizaciones' } },
  { path: '/mis-avisos', name: 'notices', component: () => import('./features/space/NoticesView.vue'), meta: { title: 'Reportes y medidas' } },
  { path: `/organizaciones/:organizationId(${ID})/gestion`, name: 'manage-organization', component: () => import('./features/organizations/ManageOrganizationView.vue'), props: true, meta: { title: 'Gestionar organización' } },
  // El mismo recorrido con contexto personal o de entidad explícito en la dirección.
  ...([['personal', '/mis-oportunidades', '/mis-novedades'], ['organization', `/organizaciones/:organizationId(${ID})/oportunidades`, `/organizaciones/:organizationId(${ID})/novedades`]] as const).flatMap(([context, opportunities, publications]): RouteRecordRaw[] => [
    { path: opportunities, name: `${context}-opportunities`, component: () => import('./features/opportunities/ManagedOpportunitiesView.vue'), props: true, meta: { title: 'Gestionar oportunidades' } },
    { path: `${opportunities}/nueva`, name: `${context}-opportunity-new`, component: () => import('./features/opportunities/NewOpportunityView.vue'), props: true, meta: { title: 'Nueva oportunidad' } },
    { path: `${opportunities}/:id(${ID})`, name: `${context}-opportunity`, component: () => import('./features/opportunities/ManagedOpportunityView.vue'), props: true, meta: { title: 'Gestionar oportunidad' } },
    { path: publications, name: `${context}-publications`, component: () => import('./features/publications/ManagedPublicationsView.vue'), props: true, meta: { title: 'Gestionar novedades' } },
    { path: `${publications}/nueva`, name: `${context}-publication-new`, component: () => import('./features/publications/NewPublicationView.vue'), props: true, meta: { title: 'Nueva publicación' } },
    { path: `${publications}/:id(${ID})`, name: `${context}-publication`, component: () => import('./features/publications/ManagedPublicationView.vue'), props: true, meta: { title: 'Gestionar publicación' } },
  ]),
  { path: '/gestion/:section?', name: 'governance', component: () => import('./features/governance/GovernanceView.vue'), props: true, meta: { title: 'Gestión' } },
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
