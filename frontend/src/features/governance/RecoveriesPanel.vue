<script setup lang="ts">
import { ref } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import PagerNav from '../shared/PagerNav.vue';
import DecisionDialog from './DecisionDialog.vue';
import { business } from '../../api/business.ts';
import { recoveryRequest } from '../../api/contracts.ts';
import type { Infer } from '../../api/shape.ts';
import { day, reviewStates } from '../shared/labels.ts';
import { useAction, useList } from '../shared/loading.ts';
const list = useList((page, signal) => business.list('administration/recovery-requests/', recoveryRequest, { query: { page }, signal }));
const selected = ref<Infer<typeof recoveryRequest> | null>(null);
const { busy, notice, errors, run, clear } = useAction();
async function decide(value: { decision: string; reason: string }) {
  const id = selected.value!.id;
  if (await run(() => business.act(`administration/recovery-requests/${id}/decision/`, recoveryRequest, { decision: value.decision, reason: value.reason }), { title: 'Decisión registrada', message: 'La respuesta se enviará al correo indicado.' })) { selected.value = null; await list.reload(); }
}
</script>

<template>
  <div class="stack"><ActionNotice v-if="!selected" :notice="notice" /><AsyncState :loading="list.loading.value" :problem="list.problem.value" :has-data="!!list.data.value" :empty="!list.items.value.length" empty-title="No hay solicitudes de recuperación." @retry="list.reload"><ul class="record-list"><li v-for="item in list.items.value" :key="item.id"><div class="record-head"><strong>{{ item.claimed_email }}</strong><StatusBadge :label="reviewStates[item.status].label" :tone="reviewStates[item.status].tone" /></div><p class="muted">Recibida el {{ day(item.created_at) }} · {{ item.account_id ? 'Corresponde a una cuenta' : 'No corresponde a ninguna cuenta' }}</p><p v-if="item.reply_contact">Responder a: {{ item.reply_contact }}</p><p class="preserve">{{ item.statement }}</p><p v-if="item.decision_reason" class="preserve"><strong>Motivo:</strong> {{ item.decision_reason }}</p><BaseButton v-if="item.status === 'pending'" label="Revisar" size="small" variant="secondary" @click="clear(); selected = item" /></li></ul><PagerNav v-model:page="list.page.value" :pages="list.pages.value" /></AsyncState>
    <DecisionDialog :model-value="!!selected" title="Revisar recuperación" description="Aprobar entrega el acceso de esa cuenta al nuevo correo. Comprueba la identidad por otra vía." :busy="busy" :notice="notice" :errors="errors" @update:model-value="selected = null" @decide="decide"><p class="preserve quote">{{ selected?.statement }}</p></DecisionDialog>
  </div>
</template>
