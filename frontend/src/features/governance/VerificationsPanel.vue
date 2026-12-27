<script setup lang="ts">
import { ref } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import SelectField from '../../components/SelectField.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import PagerNav from '../shared/PagerNav.vue';
import DecisionDialog from './DecisionDialog.vue';
import { business } from '../../api/business.ts';
import { verification } from '../../api/contracts.ts';
import type { Infer } from '../../api/shape.ts';
import { day, reviewStates } from '../shared/labels.ts';
import { optional, useAction, useList } from '../shared/loading.ts';
import { useScopes } from './scopes.ts';
const { nameOf } = useScopes();
const status = ref('pending');
const list = useList((page, signal) => business.list('academic/verifications/', verification, { query: { page, status: status.value }, signal }), [status]);
const selected = ref<Infer<typeof verification> | null>(null);
const { busy, notice, errors, run, clear } = useAction();
async function decide(value: { decision: string; reason: string; evidence: string }) {
  const id = selected.value!.id;
  if (await run(() => business.act(`academic/verifications/${id}/decision/`, verification, { decision: value.decision, reason: value.reason, evidence_reference: optional(value.evidence) }), { title: 'Decisión registrada', message: 'La persona ya puede verla.' })) { selected.value = null; await list.reload(); }
}
</script>

<template>
  <div class="stack"><ActionNotice v-if="!selected" :notice="notice" /><SelectField v-model="status" class="context-field" label="Estado" placeholder="Todos" :options="[{ value: 'pending', label: 'En revisión' }, { value: 'approved', label: 'Aprobadas' }, { value: 'rejected', label: 'No aprobadas' }]" />
    <AsyncState :loading="list.loading.value" :problem="list.problem.value" :has-data="!!list.data.value" :empty="!list.items.value.length" empty-title="No hay solicitudes en este estado." @retry="list.reload"><ul class="record-list"><li v-for="item in list.items.value" :key="item.id"><div class="record-head"><strong>{{ nameOf(item.academic_scope_id) }}</strong><StatusBadge :label="reviewStates[item.status].label" :tone="reviewStates[item.status].tone" /></div><p class="muted">{{ item.method === 'manual' ? 'Revisión solicitada' : 'Correo institucional' }} el {{ day(item.created_at) }}</p><p class="muted">Cuenta <code class="id-code">{{ item.account_id }}</code></p><p v-if="item.evidence_reference && item.method === 'manual'" class="preserve"><strong>Respaldo indicado:</strong> {{ item.evidence_reference }}</p><p v-if="item.decision_reason && item.method === 'manual'" class="preserve"><strong>Motivo:</strong> {{ item.decision_reason }}</p><BaseButton v-if="item.status === 'pending'" label="Revisar" size="small" variant="secondary" @click="clear(); selected = item" /></li></ul><PagerNav v-model:page="list.page.value" :pages="list.pages.value" /></AsyncState>
    <DecisionDialog :model-value="!!selected" title="Revisar verificación" description="Aprobar abre a la persona la bolsa y la publicación. Conservará ese acceso." evidence :busy="busy" :notice="notice" :errors="errors" @update:model-value="selected = null" @decide="decide"><p v-if="selected?.evidence_reference" class="preserve quote">{{ selected.evidence_reference }}</p></DecisionDialog>
  </div>
</template>
