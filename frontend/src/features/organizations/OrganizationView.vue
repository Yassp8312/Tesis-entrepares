<script setup lang="ts">
import StatusBadge from '../../components/StatusBadge.vue';
import AsyncState from '../shared/AsyncState.vue';
import { business } from '../../api/business.ts';
import { organizationPublic } from '../../api/contracts.ts';
import { find, organizationKinds } from '../shared/labels.ts';
import { useLoad } from '../shared/loading.ts';
const props = defineProps<{ id: string }>();
const { data, problem, loading, reload } = useLoad(signal => business.get(`organizations/${props.id}/`, organizationPublic, { signal }), [() => props.id]);
</script>

<template>
  <div class="container page"><AsyncState :loading="loading" :problem="problem" :has-data="!!data" @retry="reload"><article v-if="data" class="reading">
    <p class="eyebrow">{{ find(organizationKinds, data.kind) }}</p><h1>{{ data.name }}</h1><div class="badge-row"><StatusBadge v-if="data.verified" label="Organización verificada" tone="info" icon="verificado" /></div>
    <p v-if="data.description" class="lead preserve">{{ data.description }}</p><p class="fine-print">La verificación comprueba a la entidad y a quien la representa. No avala cada proyecto que publica.</p>
  </article></AsyncState></div>
</template>
