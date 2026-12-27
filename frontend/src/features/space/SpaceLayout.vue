<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { RouterLink } from 'vue-router';
import RequireSession from '../shared/RequireSession.vue';
import InlineNotice from '../../components/InlineNotice.vue';
import { useIdentity } from '../identity/context.ts';
import { sections } from '../governance/sections.ts';
const { session } = useIdentity();
// Se conserva la última orientación válida mientras se vuelve a comprobar la sesión.
const access = ref(session.state.access);
watch(() => [session.state.access, session.state.status] as const, ([value, status]) => {
  if (value) access.value = value; else if (['anonymous', 'closing', 'unavailable'].includes(status)) access.value = null;
});
const governs = computed(() => sections.some(section => section.capabilities.some(code => access.value?.personal_capabilities.includes(code))));
</script>

<template>
  <RequireSession>
    <div class="container space">
      <nav class="space-nav" aria-label="Mi espacio">
        <p class="eyebrow">MI ESPACIO</p>
        <ul>
          <li><RouterLink to="/mi-perfil">Mi perfil</RouterLink></li>
          <li><RouterLink to="/mi-verificacion">Verificación</RouterLink></li>
          <li><RouterLink to="/mis-oportunidades">Mis oportunidades</RouterLink></li>
          <li><RouterLink to="/mis-novedades">Mis novedades</RouterLink></li>
          <li><RouterLink to="/mis-organizaciones">Organizaciones</RouterLink></li>
          <li><RouterLink to="/mis-avisos">Reportes y medidas</RouterLink></li>
          <li v-if="governs"><RouterLink to="/gestion">Gestión</RouterLink></li>
          <li><RouterLink to="/mi-cuenta">Mi cuenta</RouterLink></li>
        </ul>
      </nav>
      <div class="space-main">
        <InlineNotice v-for="text in access?.restriction_summary ?? []" :key="text" class="space-restriction" title="Tienes una medida activa" :message="`${text} Puedes consultarla y pedir su revisión en «Reportes y medidas».`" tone="warning" />
        <slot />
      </div>
    </div>
  </RequireSession>
</template>
