<script setup lang="ts">
import { reactive, ref } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import TextAreaField from '../../components/TextAreaField.vue';
import TextField from '../../components/TextField.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import CatalogPicker from '../shared/CatalogPicker.vue';
import PagerNav from '../shared/PagerNav.vue';
import DecisionDialog from './DecisionDialog.vue';
import { business } from '../../api/business.ts';
import { domain } from '../../api/contracts.ts';
import type { Infer } from '../../api/shape.ts';
import { reviewStates } from '../shared/labels.ts';
import { useAction, useList } from '../shared/loading.ts';
const list = useList((page, signal) => business.list('governance/institutional-domains/', domain, { query: { page }, signal }));
const form = reactive({ domain: '', institution: null as { id: string; name: string } | null, evidence: '' });
const creation = useAction(); const decision = useAction();
const selected = ref<Infer<typeof domain> | null>(null);
async function add() {
  if (!form.institution) { creation.errors.value = { institution_id: 'Elige la institución.' }; return; }
  if (await creation.run(() => business.create('governance/institutional-domains/', domain, { domain_ascii: form.domain.trim().toLowerCase(), institution_id: form.institution!.id, evidence_reference: form.evidence.trim() }), { title: 'Dominio registrado', message: 'Falta reconocerlo para que verifique cuentas.' })) { Object.assign(form, { domain: '', evidence: '' }); await list.reload(); }
}
async function decide(value: { decision: string; reason: string; evidence: string }) {
  const id = selected.value!.id;
  if (await decision.run(() => business.act(`governance/institutional-domains/${id}/decision/`, domain, { status: value.decision, reason: value.reason, evidence_reference: value.evidence }), { title: 'Decisión registrada', message: 'Las verificaciones ya concedidas no cambian.' })) { selected.value = null; await list.reload(); }
}
</script>

<template>
  <div class="stack"><ActionNotice v-if="!selected" :notice="decision.notice.value" /><AsyncState :loading="list.loading.value" :problem="list.problem.value" :has-data="!!list.data.value" :empty="!list.items.value.length" empty-title="No hay dominios registrados." @retry="list.reload"><ul class="record-list"><li v-for="item in list.items.value" :key="item.id"><div class="record-head"><strong>{{ item.domain_ascii }}</strong><StatusBadge :label="item.status === 'pending' ? 'Sin reconocer' : reviewStates[item.status].label" :tone="reviewStates[item.status].tone" /></div><p v-if="item.evidence_reference" class="preserve">{{ item.evidence_reference }}</p><BaseButton v-if="item.status !== 'withdrawn'" label="Decidir" size="small" variant="secondary" @click="decision.clear(); selected = item" /></li></ul><PagerNav v-model:page="list.page.value" :pages="list.pages.value" /></AsyncState>
    <form class="long-form" novalidate @submit.prevent="add"><section><h2>Registrar dominio</h2><ActionNotice :notice="creation.notice.value" /><TextField v-model="form.domain" label="Dominio" hint="Lo que va después de la arroba, por ejemplo uci.cu." required maxlength="253" :error="creation.errors.value.domain_ascii" /><CatalogPicker v-model="form.institution" kind="institutions" label="Institución" required :error="creation.errors.value.institution_id" /><TextAreaField v-model="form.evidence" label="Cómo se comprobó" :rows="2" required maxlength="5000" :error="creation.errors.value.evidence_reference" /><div class="form-actions"><BaseButton type="submit" label="Registrar dominio" :loading="creation.busy.value" /></div></section></form>
    <DecisionDialog :model-value="!!selected" :title="`Decidir sobre ${selected?.domain_ascii ?? 'el dominio'}`" description="Un dominio reconocido verifica automáticamente a quien confirme un correo con él." :options="selected?.status === 'recognized' ? [{ value: 'withdrawn', label: 'Retirar reconocimiento' }] : [{ value: 'recognized', label: 'Reconocer' }, { value: 'withdrawn', label: 'Retirar' }]" evidence :busy="decision.busy.value" :notice="decision.notice.value" :errors="decision.errors.value" @update:model-value="selected = null" @decide="decide" /></div>
</template>
