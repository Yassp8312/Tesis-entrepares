<script setup lang="ts">
import { computed, defineAsyncComponent } from 'vue';
import type { Component } from 'vue';
import { RouterLink } from 'vue-router';
import BrandIcon from '../../components/BrandIcon.vue';
import PageHeading from '../shared/PageHeading.vue';
import SpaceLayout from '../space/SpaceLayout.vue';
import { useIdentity } from '../identity/context.ts';
import { sections } from './sections.ts';
import type { SectionSlug } from './sections.ts';
const props = defineProps<{ section?: string }>();
const { session } = useIdentity();
const views: Record<SectionSlug, Component> = {
  verificaciones: defineAsyncComponent(() => import('./VerificationsPanel.vue')), investigadores: defineAsyncComponent(() => import('./ResearchersPanel.vue')),
  delegaciones: defineAsyncComponent(() => import('./GrantsPanel.vue')), ambitos: defineAsyncComponent(() => import('./ScopesPanel.vue')),
  dominios: defineAsyncComponent(() => import('./DomainsPanel.vue')), organizaciones: defineAsyncComponent(() => import('./OrganizationsPanel.vue')),
  reportes: defineAsyncComponent(() => import('./ReportsPanel.vue')), ocultos: defineAsyncComponent(() => import('./HiddenPanel.vue')), revisiones: defineAsyncComponent(() => import('./ReviewsPanel.vue')),
  destacados: defineAsyncComponent(() => import('./HighlightsPanel.vue')), recuperaciones: defineAsyncComponent(() => import('./RecoveriesPanel.vue')),
  historial: defineAsyncComponent(() => import('./AuditPanel.vue')),
};
const allowed = computed(() => sections.filter(item => item.capabilities.some(code => session.state.access?.personal_capabilities.includes(code))));
const current = computed(() => sections.find(item => item.slug === props.section));
</script>

<template>
  <SpaceLayout>
    <template v-if="current"><RouterLink class="text-link" to="/gestion">← Todas las funciones</RouterLink><PageHeading eyebrow="GESTIÓN" :title="current.title" :lead="current.text" /><component :is="views[current.slug]" :key="current.slug" /></template>
    <template v-else><PageHeading eyebrow="GESTIÓN" title="Tus funciones." lead="Cada decisión queda registrada con tu cuenta, la fecha y el motivo." />
      <ul v-if="allowed.length" class="function-list"><li v-for="item in allowed" :key="item.slug"><RouterLink :to="`/gestion/${item.slug}`"><span><strong>{{ item.title }}</strong><small>{{ item.text }}</small></span><BrandIcon name="flecha" /></RouterLink></li></ul>
      <p v-else class="muted" role="status">Tu cuenta no tiene funciones de gestión.</p></template>
  </SpaceLayout>
</template>
