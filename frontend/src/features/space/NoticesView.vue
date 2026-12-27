<script setup lang="ts">
import { ref } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import ConfirmDialog from '../shared/ConfirmDialog.vue';
import MeasureFacts from '../shared/MeasureFacts.vue';
import PageHeading from '../shared/PageHeading.vue';
import PagerNav from '../shared/PagerNav.vue';
import SpaceLayout from './SpaceLayout.vue';
import { business } from '../../api/business.ts';
import { measure, receipt, reviewRequest } from '../../api/contracts.ts';
import { day, reviewStates } from '../shared/labels.ts';
import { useAction, useList } from '../shared/loading.ts';
const measures = useList((page, signal) => business.list('me/measures/', measure, { query: { page }, signal }));
const reviews = useList((page, signal) => business.list('me/measure-review-requests/', reviewRequest, { query: { page }, signal }));
const reports = useList((page, signal) => business.list('me/reports/', receipt, { query: { page }, signal }));
const outcomes = { upheld: 'Se mantuvo la medida', revoked: 'La medida se retiró', replaced: 'La medida se sustituyó' } as const;
const target = ref<string | null>(null);
const { busy, notice, errors, run } = useAction();
const reviewed = (id: string) => reviews.items.value.some(item => item.measure_id === id);
async function ask(reason: string) {
  const id = target.value!;
  if (await run(() => business.create(`me/measures/${id}/review-requests/`, reviewRequest, { reason }), { title: 'Revisión solicitada', message: 'Una persona autorizada leerá tu explicación.' })) { target.value = null; await reviews.reload(); }
}
</script>

<template>
  <SpaceLayout><PageHeading eyebrow="REPORTES Y MEDIDAS" title="Lo que se decidió, a la vista." lead="Aquí ves las medidas sobre tu cuenta, tus solicitudes de revisión y el estado de tus reportes." /><ActionNotice v-if="!target" :notice="notice" />
    <section class="block"><h2>Medidas sobre tu cuenta</h2><AsyncState :loading="measures.loading.value" :problem="measures.problem.value" :has-data="!!measures.data.value" :empty="!measures.items.value.length" empty-title="No tienes medidas." @retry="measures.reload"><ul class="record-list"><li v-for="item in measures.items.value" :key="item.id"><MeasureFacts :measure="item" /><BaseButton v-if="!item.revoked_at && !reviewed(item.id)" label="Pedir una revisión" variant="secondary" size="small" @click="target = item.id" /></li></ul><PagerNav v-model:page="measures.page.value" :pages="measures.pages.value" /></AsyncState></section>
    <section class="block"><h2>Tus solicitudes de revisión</h2><AsyncState :loading="reviews.loading.value" :problem="reviews.problem.value" :has-data="!!reviews.data.value" :empty="!reviews.items.value.length" empty-title="No has pedido revisiones." @retry="reviews.reload"><ul class="record-list"><li v-for="item in reviews.items.value" :key="item.id"><div class="record-head"><strong>Enviada el {{ day(item.created_at) }}</strong><StatusBadge :label="item.resolution ? outcomes[item.resolution.outcome] : 'En revisión'" :tone="item.resolution ? 'neutral' : 'info'" /></div><p class="preserve">{{ item.reason }}</p><p v-if="item.resolution" class="preserve"><strong>Respuesta:</strong> {{ item.resolution.reason }}</p></li></ul><PagerNav v-model:page="reviews.page.value" :pages="reviews.pages.value" /></AsyncState></section>
    <section class="block"><h2>Reportes que enviaste</h2><AsyncState :loading="reports.loading.value" :problem="reports.problem.value" :has-data="!!reports.data.value" :empty="!reports.items.value.length" empty-title="No has enviado reportes." @retry="reports.reload"><ul class="record-list record-list--tight"><li v-for="item in reports.items.value" :key="item.id"><strong>{{ day(item.submitted_at) }}</strong><StatusBadge :label="reviewStates[item.status].label" :tone="reviewStates[item.status].tone" /></li></ul><PagerNav v-model:page="reports.page.value" :pages="reports.pages.value" /></AsyncState></section>
    <ConfirmDialog v-if="target" :model-value="true" title="Pedir una revisión" description="Explica por qué la medida no corresponde. Mientras se revisa, sigue vigente." action="Enviar solicitud" reason="Tu explicación" :reason-error="errors.reason" :busy="busy" :notice="notice" @update:model-value="target = null" @confirm="ask" />
  </SpaceLayout>
</template>
