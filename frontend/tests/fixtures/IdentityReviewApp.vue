<script setup lang="ts">
import { computed } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import App from '../../src/App.vue';
import SelectField from '../../src/components/SelectField.vue';
import { identityScreens } from '../../src/features/identity/presentation.ts';

const route = useRoute();
const router = useRouter();
const current = computed(() => identityScreens.find(screen => screen.path === route.path) ?? identityScreens[0]);
const modes = computed(() => {
  const request = ['register', 'request-reset', 'recover-account'].includes(current.value.flow);
  const linked = ['confirm-email', 'reset-password'].includes(current.value.flow);
  return [
    { value: 'ready', label: 'Lista para completar' },
    { value: 'submitting', label: 'Enviando (simulado)' },
    { value: 'field-error', label: 'Error de validación (simulado)' },
    { value: 'network', label: 'Fallo de conexión (simulado)' },
    { value: 'throttled', label: 'Límite de intentos (simulado)' },
    { value: request ? 'accepted' : 'success', label: request ? 'Solicitud aceptada (simulada)' : 'Resultado correcto (simulado)' },
    ...(linked ? [{ value: 'missing-link', label: 'Sin enlace' }, { value: 'invalid-link', label: 'Enlace inválido (simulado)' }, { value: 'expired-link', label: 'Enlace caducado (simulado)' }, { value: 'unavailable-link', label: 'Enlace ya no disponible (simulado)' }] : []),
  ];
});
function changeScreen(path: string) { void router.push({ path, query: { manual: route.query.manual } }); }
function changeScenario(scenario: string) { void router.push({ path: route.path, query: { ...route.query, scenario } }); }
function skipPreview(event: MouseEvent) {
  // La maqueta usa rutas con hash; el ancla del App público usa historial HTML5.
  if (event.target instanceof Element && event.target.closest('a.skip-link')) {
    event.preventDefault(); document.getElementById('contenido')?.focus();
  }
}
</script>

<template>
  <aside class="identity-review" aria-label="Controles de la vista previa">
    <div class="container">
      <div class="identity-review-heading"><strong>Vista previa de identidad · SP03-T01</strong><p>Solo datos ficticios. Todos los resultados son simulados: no se crean cuentas, no se envían correos y no se consulta la API.</p></div>
      <div class="identity-review-controls">
        <SelectField label="Pantalla de revisión" :model-value="current.path" :options="identityScreens.map(screen => ({value: screen.path, label: screen.flow === 'confirm-email' ? 'Confirmación de correo' : screen.title}))" @update:model-value="changeScreen" />
        <SelectField label="Estado de revisión" :model-value="String(route.query.scenario || 'ready')" :options="modes" @update:model-value="changeScenario" />
        <label class="identity-review-check"><input type="checkbox" :checked="route.query.manual === 'yes'" @change="router.push({path: route.path, query: {...route.query, manual: ($event.target as HTMLInputElement).checked ? 'yes' : undefined}})" />Simular procedimiento de recuperación sin correo habilitado</label>
      </div>
    </div>
  </aside>
  <div class="identity-review-shell" @click.capture="skipPreview"><App /></div>
</template>

<style>
.identity-review { background: var(--ep-info-bg); border-bottom: 1px solid var(--ep-control); padding-block: 18px; font-size: 15px; }
.identity-review-shell { display: contents; }
.identity-review-heading { display: flex; flex-wrap: wrap; gap: 8px 32px; justify-content: space-between; }
.identity-review-heading p { max-width: 650px; }
.identity-review-controls { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 22px; align-items: center; margin-top: 16px; }
.identity-review-controls .ep-field { gap: 4px; }
.identity-review-controls .ep-control { font-size: 15px; }
.identity-review-check { display: flex; align-items: center; gap: 10px; min-height: 44px; cursor: pointer; }
.identity-review-check input { width: 20px; height: 20px; flex-shrink: 0; }
@media(max-width: 700px) { .identity-review-controls { grid-template-columns: 1fr; gap: 12px; } }
</style>
