<script setup lang="ts">
import { computed, onUnmounted, shallowRef, watch } from 'vue';
import IdentityScreen from './IdentityScreen.vue';
import { useIdentity } from './context.ts';
import { createIdentityJourney } from './journey.ts';
import type { IdentityFlow } from './presentation.ts';

const props = defineProps<{ flow: IdentityFlow }>();
const { session, links } = useIdentity();
const journey = shallowRef(createIdentityJourney(props.flow, session, links));
watch(() => props.flow, flow => { journey.value.dispose(); journey.value = createIdentityJourney(flow, session, links); });
watch(links.revision, () => {
  if (links.read(props.flow)) { journey.value.dispose(); journey.value = createIdentityJourney(props.flow, session, links); }
});
onUnmounted(() => journey.value.dispose());
const hasLink = computed(() => { links.revision.value; return links.read(props.flow) !== null; });
const state = computed(() => props.flow === 'login' && journey.value.state.phase === 'success' && session.state.status !== 'authenticated' ? 'ready' : journey.value.state.phase);
</script>

<template>
  <IdentityScreen :key="`${flow}-${session.state.privacyEpoch}-${['confirm-email', 'reset-password'].includes(flow) ? links.revision.value : 0}`" :flow="flow" :state="state" :problem="journey.state.problem"
    :has-link="hasLink" :manual-recovery-available="true" @submit="journey.submit" @edit="journey.edit" />
</template>
