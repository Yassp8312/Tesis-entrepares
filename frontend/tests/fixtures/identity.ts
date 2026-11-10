import { createApp } from 'vue';
import { createRouter, createWebHashHistory } from 'vue-router';
import IdentityReviewApp from './IdentityReviewApp.vue';
import IdentityPreview from './IdentityPreview.vue';
import { identityScreens } from '../../src/features/identity/presentation.ts';
import { routes } from '../../src/router.ts';
import '../../src/assets/tokens.css';
import '../../src/assets/app.css';
import '../../src/components/components.css';

const router = createRouter({
  history: createWebHashHistory(),
  routes: [...identityScreens.map(screen => ({ path: screen.path, component: IdentityPreview, props: { flow: screen.flow }, meta: { title: screen.title } })), ...routes],
  scrollBehavior: () => ({ top: 0 }),
});
router.afterEach(to => { document.title = `Vista previa · ${to.meta.title} · Entrepares`; });
if (!location.hash || location.hash === '#/') await router.replace('/registro');
createApp(IdentityReviewApp).use(router).mount('#app');
