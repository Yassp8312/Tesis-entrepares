<script setup lang="ts">
import { ref } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import PagerNav from '../shared/PagerNav.vue';
import DecisionDialog from './DecisionDialog.vue';
import { business } from '../../api/business.ts';
import { organizationVerification } from '../../api/contracts.ts';
import type { Infer } from '../../api/shape.ts';
import { day, reviewStates } from '../shared/labels.ts';
import { optional, useAction, useList } from '../shared/loading.ts';
const list = useList((page, signal) => business.list('administration/organization-verifications/', organizationVerification, { query: { page }, signal }));
const selected = ref<Infer<typeof organizationVerification> | null>(null);
const { busy, notice, errors, run, clear } = useAction();
async function decide(value: { decision: string; reason: string; evidence: string }) {
  const id = selected.value!.id;
  if (await run(() => business.act(`administration/organization-verifications/${id}/decision/`, organizationVerification, { decision: value.decision, reason: value.reason, evidence_reference: optional(value.evidence) }), { title: 'Decisión registrada', message: value.decision === 'approved' ? 'Quien la solicitó es ahora su primera persona representante.' : 'La persona puede leer el motivo.' })) { selected.value = null; await list.reload(); }
}
</script>

<template>
  <div class="stack"><ActionNotice v-if="!selected" :notice="notice" /><AsyncState :loading="list.loading.value" :problem="list.problem.value" :has-data="!!list.data.value" :empty="!list.items.value.length" empty-title="No hay solicitudes de organizaciones." @retry="list.reload"><ul class="record-list"><li v-for="item in list.items.value" :key="item.id"><div class="record-head"><strong>Solicitud del {{ day(item.created_at) }}</strong><StatusBadge :label="reviewStates[item.status].label" :tone="reviewStates[item.status].tone" /></div><p class="muted">Entidad <code class="id-code">{{ item.organization_id }}</code></p><p class="muted">Solicitante <code class="id-code">{{ item.requested_by }}</code></p><p v-if="item.evidence_reference" class="preserve"><strong>Respaldo indicado:</strong> {{ item.evidence_reference }}</p><p v-if="item.decision_reason" class="preserve"><strong>Motivo:</strong> {{ item.decision_reason }}</p><BaseButton v-if="item.status === 'pending'" label="Revisar" size="small" variant="secondary" @click="clear(); selected = item" /></li></ul><PagerNav v-model:page="list.page.value" :pages="list.pages.value" /></AsyncState>
    <DecisionDialog :model-value="!!selected" title="Revisar organización" description="Comprueba que la entidad existe y que la persona puede representarla." evidence :busy="busy" :notice="notice" :errors="errors" @update:model-value="selected = null" @decide="decide"><p v-if="selected?.evidence_reference" class="preserve quote">{{ selected.evidence_reference }}</p></DecisionDialog>
  </div>
</template>
