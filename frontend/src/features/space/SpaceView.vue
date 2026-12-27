<script setup lang="ts">
import { computed } from 'vue';
import { RouterLink } from 'vue-router';
import BrandIcon from '../../components/BrandIcon.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import PageHeading from '../shared/PageHeading.vue';
import SpaceLayout from './SpaceLayout.vue';
import { business } from '../../api/business.ts';
import { ownProfile } from '../../api/contracts.ts';
import { ApiClientError } from '../../api/errors.ts';
import { useLoad } from '../shared/loading.ts';
import { useIdentity } from '../identity/context.ts';
const { session } = useIdentity();
const profile = useLoad(async signal => {
  try { return { name: (await business.get('me/profile/', ownProfile, { signal })).full_name as string | null }; }
  catch (error) { if (error instanceof ApiClientError && error.problem?.code === 'NOT_FOUND') return { name: null }; throw error; }
});
const steps = computed(() => [
  { to: '/mi-perfil', title: 'Completa tu perfil', text: 'Cuenta tu formación, tus intereses y cómo contactarte.', done: !!profile.data.value?.name },
  { to: '/mi-verificacion', title: 'Verifica tu cuenta', text: 'Abre la bolsa de perfiles y la publicación.', done: !!session.state.access?.personal_verified },
  { to: '/mis-oportunidades', title: 'Publica lo que necesitas', text: 'Describe el proyecto y a quién buscas.', done: null },
]);
</script>

<template>
  <SpaceLayout><PageHeading eyebrow="TU ESPACIO EN ENTREPARES" :title="profile.data.value?.name ? `Hola, ${profile.data.value.name.split(' ')[0]}.` : 'Empieza por aquí.'" lead="Lo necesario para encontrar con quién construir." />
    <ol class="editorial-list"><li v-for="(step, index) in steps" :key="step.to"><span class="list-number" aria-hidden="true">0{{ index + 1 }}</span><div><h2 class="item-title"><RouterLink :to="step.to">{{ step.title }}</RouterLink></h2><p>{{ step.text }}</p><StatusBadge v-if="step.done !== null" :label="step.done ? 'Listo' : 'Pendiente'" :tone="step.done ? 'success' : 'neutral'" /></div><RouterLink :to="step.to" :aria-label="step.title"><BrandIcon name="flecha" /></RouterLink></li></ol>
  </SpaceLayout>
</template>
