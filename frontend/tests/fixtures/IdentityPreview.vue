<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue';
import { useRoute } from 'vue-router';
import IdentityScreen from '../../src/features/identity/IdentityScreen.vue';
import { identityProblem } from '../../src/features/identity/presentation.ts';
import type { IdentityFlow, IdentityState, IdentitySubmission } from '../../src/features/identity/presentation.ts';
import { ApiClientError } from '../../src/api/errors.ts';

const props = defineProps<{ flow: IdentityFlow }>();
const route = useRoute();
const localState = ref<IdentityState | null>(null);
let timer: ReturnType<typeof setTimeout> | undefined;
const scenario = computed(() => String(route.query.scenario || 'ready'));
const state = computed<IdentityState>(() => localState.value ?? (scenario.value === 'field-error' || scenario.value === 'network' || scenario.value === 'throttled' ? 'error' : ['ready', 'submitting', 'accepted', 'success', 'invalid-link', 'expired-link', 'unavailable-link'].includes(scenario.value) ? scenario.value as IdentityState : 'ready'));
const problem = computed(() => {
  if (scenario.value === 'network') return identityProblem(props.flow, new ApiClientError('network'));
  const code = scenario.value === 'throttled' ? 'THROTTLED' : 'VALIDATION_ERROR';
  return identityProblem(props.flow, new ApiClientError('api', 400, '11111111-1111-4111-8111-111111111111', {
    code, message: 'Respuesta sintética de prueba.', request_id: '11111111-1111-4111-8111-111111111111',
    fields: [{ path: props.flow === 'reset-password' ? 'new_password' : props.flow === 'recover-account' ? 'claimed_email' : 'email', code: 'invalid', message: 'Revisa este dato de ejemplo.' }],
  }));
});
watch(() => route.fullPath, () => { clearTimeout(timer); localState.value = null; });
onUnmounted(() => clearTimeout(timer));
function submit(_submission: IdentitySubmission) {
  localState.value = 'submitting';
  timer = setTimeout(() => {
    localState.value = ['register', 'request-reset', 'recover-account'].includes(props.flow) ? 'accepted' : 'success';
  }, 650);
}
</script>

<template>
  <IdentityScreen :key="`${flow}-${route.query.scenario}-${route.query.manual}`" :flow="flow" :state="state" :problem="state === 'error' ? problem : undefined"
    :has-link="scenario !== 'missing-link'" :manual-recovery-available="route.query.manual === 'yes'" @submit="submit" @edit="state === 'error' ? localState = 'ready' : undefined" />
</template>
