<script setup lang="ts">
import { computed, reactive, ref } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import SelectField from '../../components/SelectField.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import TextAreaField from '../../components/TextAreaField.vue';
import AccountPicker from '../shared/AccountPicker.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import PagerNav from '../shared/PagerNav.vue';
import AwardsList from './AwardsList.vue';
import DecisionDialog from './DecisionDialog.vue';
import { business } from '../../api/business.ts';
import { badge, researcherRequest } from '../../api/contracts.ts';
import type { Infer } from '../../api/shape.ts';
import { day, reviewStates } from '../shared/labels.ts';
import { useAction, useList } from '../shared/loading.ts';
import { useIdentity } from '../identity/context.ts';
import { useScopes } from './scopes.ts';
const { session } = useIdentity(); const { options, nameOf } = useScopes();
const can = (code: string) => session.state.access?.personal_capabilities.includes(code) ?? false;
const actions = computed(() => [...(can('academics.researcher.request') ? [{ value: 'request', label: 'Proponer para que otra persona decida' }] : []), ...(can('academics.researcher.award') ? [{ value: 'award', label: 'Conceder directamente' }] : [])]);
const list = useList((page, signal) => business.list('academic/researcher-requests/', researcherRequest, { query: { page }, signal }));
const form = reactive({ account: '', scope: '', justification: '', action: '' }); const version = ref(0);
const awards = ref<InstanceType<typeof AwardsList> | null>(null);
const creation = useAction(); const decision = useAction();
const selected = ref<Infer<typeof researcherRequest> | null>(null);
async function send() {
  const missing: Record<string, string> = {};
  if (!form.account) missing.account_id = 'Busca y elige a una persona.'; if (!form.scope) missing.academic_scope_id = 'Elige el ámbito.'; if (!form.action) missing.action = 'Elige qué hacer.';
  if (Object.keys(missing).length) { creation.errors.value = missing; return; }
  const body = { account_id: form.account, academic_scope_id: form.scope, justification: form.justification.trim() };
  const done = form.action === 'award'
    ? await creation.run(() => business.create('academic/researcher-awards/', badge, { ...body, source_request_id: null }), { title: 'Distinción concedida', message: 'Aparece en el perfil de la persona.' })
    : await creation.run(() => business.create('academic/researcher-requests/', researcherRequest, body), { title: 'Propuesta enviada', message: 'La decidirá quien tenga esa función en el ámbito.' });
  if (done) { Object.assign(form, { account: '', justification: '' }); version.value++; await Promise.all([list.reload(), awards.value?.reload()]); }
}
async function decide(value: { decision: string; reason: string }) {
  const id = selected.value!.id;
  if (await decision.run(() => business.act(`academic/researcher-requests/${id}/decision/`, researcherRequest, { decision: value.decision, reason: value.reason }), { title: 'Decisión registrada', message: 'La propuesta quedó resuelta.' })) { selected.value = null; await Promise.all([list.reload(), awards.value?.reload()]); }
}
</script>

<template>
  <div class="stack"><AwardsList v-if="can('academics.researcher.award')" ref="awards" :name-of="nameOf" /><h2>Propuestas</h2><ActionNotice v-if="!selected" :notice="decision.notice.value" /><AsyncState :loading="list.loading.value" :problem="list.problem.value" :has-data="!!list.data.value" :empty="!list.items.value.length" empty-title="No hay propuestas." @retry="list.reload"><ul class="record-list"><li v-for="item in list.items.value" :key="item.id"><div class="record-head"><strong>{{ nameOf(item.academic_scope_id) }}</strong><StatusBadge :label="reviewStates[item.decision].label" :tone="reviewStates[item.decision].tone" /></div><p class="muted">Propuesta el {{ day(item.created_at) }} · Cuenta <code class="id-code">{{ item.account_id }}</code></p><p class="preserve">{{ item.justification }}</p><p v-if="item.decision_reason" class="preserve"><strong>Motivo:</strong> {{ item.decision_reason }}</p><BaseButton v-if="item.decision === 'pending' && can('academics.researcher.award')" label="Decidir" size="small" variant="secondary" @click="decision.clear(); selected = item" /></li></ul><PagerNav v-model:page="list.page.value" :pages="list.pages.value" /></AsyncState>
    <form class="long-form" novalidate @submit.prevent="send"><section><h2>Reconocer a una persona</h2><ActionNotice :notice="creation.notice.value" /><AccountPicker :key="version" v-model="form.account" label="Persona" :error="creation.errors.value.account_id" /><SelectField v-model="form.scope" label="Ámbito" :options="options" required :error="creation.errors.value.academic_scope_id" /><SelectField v-model="form.action" label="Qué quieres hacer" :options="actions" required :error="creation.errors.value.action" /><TextAreaField v-model="form.justification" label="Justificación" required maxlength="5000" :error="creation.errors.value.justification" /><div class="form-actions"><BaseButton type="submit" label="Enviar" :loading="creation.busy.value" /></div></section></form>
    <DecisionDialog :model-value="!!selected" title="Decidir la distinción" :busy="decision.busy.value" :notice="decision.notice.value" :errors="decision.errors.value" @update:model-value="selected = null" @decide="decide"><p class="preserve quote">{{ selected?.justification }}</p></DecisionDialog></div>
</template>
