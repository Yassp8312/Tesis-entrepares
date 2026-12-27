<script setup lang="ts">
import StatusBadge from '../../components/StatusBadge.vue';
import type { Infer } from '../../api/shape.ts';
import type { measure as shape } from '../../api/contracts.ts';
import { contexts, day, find, restrictable } from './labels.ts';
defineProps<{ measure: Infer<typeof shape> }>();
const over = (value: string | null) => value !== null && Date.parse(value) <= Date.now();
</script>

<template>
  <div class="record-head"><strong>{{ measure.kind === 'warning' ? 'Advertencia' : 'Bloqueo de acciones' }}</strong><StatusBadge :label="measure.revoked_at ? 'Retirada' : over(measure.ends_at) ? 'Terminó' : measure.kind === 'warning' ? 'Registrada' : 'Vigente'" :tone="measure.revoked_at || over(measure.ends_at) ? 'neutral' : 'warning'" /></div>
  <p class="muted">Desde el {{ day(measure.starts_at) }}<template v-if="measure.kind === 'ban'"> · {{ measure.ends_at ? `hasta el ${day(measure.ends_at)}` : 'sin fecha de fin' }}</template></p>
  <p v-if="measure.note" class="preserve">{{ measure.note }}</p>
  <ul v-if="measure.restrictions.length" class="inline-list"><li v-for="item in measure.restrictions" :key="item.capability_code + item.context_kind">{{ find(restrictable, item.capability_code) }} · {{ find(contexts, item.context_kind).toLowerCase() }}</li></ul>
</template>
