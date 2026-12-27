<script setup lang="ts">
import { computed } from 'vue';
import { RouterLink } from 'vue-router';
import { useIdentity } from '../identity/context.ts';
const props = defineProps<{ organizationId: string }>();
const { session } = useIdentity();
const name = computed(() => session.state.access?.organization_contexts.find(item => item.organization_id === props.organizationId)?.name);
</script>

<template>
  <nav class="tabs" :aria-label="name ? `Gestión de ${name}` : 'Gestión de la organización'">
    <p v-if="name" class="tabs-context">Actúas por <strong>{{ name }}</strong></p>
    <RouterLink :to="`/organizaciones/${organizationId}/gestion`">Datos y representantes</RouterLink><RouterLink :to="`/organizaciones/${organizationId}/oportunidades`">Oportunidades</RouterLink><RouterLink :to="`/organizaciones/${organizationId}/novedades`">Novedades</RouterLink>
  </nav>
</template>
