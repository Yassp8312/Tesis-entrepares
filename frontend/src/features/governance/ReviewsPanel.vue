<script setup lang="ts">
import { ref } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import SelectField from '../../components/SelectField.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import TextAreaField from '../../components/TextAreaField.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import PagerNav from '../shared/PagerNav.vue';
import MeasureEditor from './MeasureEditor.vue';
import { business } from '../../api/business.ts';
import { reviewDecision, reviewRequest } from '../../api/contracts.ts';
import type { Infer } from '../../api/shape.ts';
import { day } from '../shared/labels.ts';
import { useAction, useList } from '../shared/loading.ts';
import { emptyMeasure, measureBody, measureProblems } from './measures.ts';
const list = useList((page, signal) => business.list('administration/measure-review-requests/', reviewRequest, { query: { page }, signal }));
const { busy, notice, errors, run, clear } = useAction();
const selected = ref<Infer<typeof reviewRequest> | null>(null); const outcome = ref(''); const reason = ref(''); const measure = ref(emptyMeasure());
const outcomes = [{ value: 'upheld', label: 'Mantener la medida' }, { value: 'revoked', label: 'Retirar la medida' }, { value: 'replaced', label: 'Sustituirla por otra' }];
function open(item: Infer<typeof reviewRequest>) { clear(); selected.value = item; outcome.value = ''; reason.value = ''; measure.value = emptyMeasure(); }
async function decide() {
  const request = selected.value!; const replaced = outcome.value === 'replaced'; const local: Record<string, string> = {};
  if (!outcome.value) local.outcome = 'Elige un resultado.'; if (!reason.value.trim()) local.reason = 'Escribe el motivo.';
  if (replaced) { Object.assign(local, measureProblems(measure.value, request.requested_by)); if (!measure.value.kind) local.measure = 'Elige la medida nueva.'; }
  if (Object.keys(local).length) { errors.value = local; notice.value = { title: 'Revisa los datos', message: 'Corrige los campos indicados.', tone: 'danger' }; return; }
  if (await run(() => business.act(`administration/measure-review-requests/${request.id}/decision/`, reviewDecision, { outcome: outcome.value, reason: reason.value.trim(), replacement: replaced ? measureBody(measure.value, request.requested_by) : null }), { title: 'Decisión registrada', message: 'La persona ya puede leerla.' })) { selected.value = null; await list.reload(); }
}
</script>

<template>
  <div class="stack"><ActionNotice :notice="notice" />
    <form v-if="selected" class="long-form" novalidate @submit.prevent="decide"><section><h2>Revisar la medida</h2><p class="preserve quote">{{ selected.reason }}</p><SelectField v-model="outcome" label="Resultado" required :options="outcomes" :error="errors.outcome" /><TextAreaField v-model="reason" label="Motivo" hint="Lo verá la persona." required maxlength="5000" :error="errors.reason" /><MeasureEditor v-if="outcome === 'replaced'" v-model="measure" :errors="errors" path="replacement" /><div class="form-actions"><BaseButton label="Volver" variant="secondary" @click="selected = null; clear()" /><BaseButton type="submit" label="Registrar decisión" :loading="busy" /></div></section></form>
    <AsyncState v-else :loading="list.loading.value" :problem="list.problem.value" :has-data="!!list.data.value" :empty="!list.items.value.length" empty-title="No hay solicitudes de revisión." @retry="list.reload"><ul class="record-list"><li v-for="item in list.items.value" :key="item.id"><div class="record-head"><strong>Solicitud del {{ day(item.created_at) }}</strong><StatusBadge :label="item.resolution ? 'Resuelta' : 'Pendiente'" :tone="item.resolution ? 'neutral' : 'info'" /></div><p class="preserve">{{ item.reason }}</p><BaseButton v-if="!item.resolution" label="Revisar" size="small" variant="secondary" @click="open(item)" /></li></ul><PagerNav v-model:page="list.page.value" :pages="list.pages.value" /></AsyncState></div>
</template>
