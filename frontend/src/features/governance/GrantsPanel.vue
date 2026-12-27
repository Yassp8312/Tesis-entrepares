<script setup lang="ts">
import { computed, reactive, ref } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import SelectField from '../../components/SelectField.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import TextField from '../../components/TextField.vue';
import AccountPicker from '../shared/AccountPicker.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import ConfirmDialog from '../shared/ConfirmDialog.vue';
import PagerNav from '../shared/PagerNav.vue';
import { business } from '../../api/business.ts';
import { capability, grant } from '../../api/contracts.ts';
import type { Infer } from '../../api/shape.ts';
import { day } from '../shared/labels.ts';
import { useAction, useList, useLoad } from '../shared/loading.ts';
import { useScopes } from './scopes.ts';
const { options, nameOf } = useScopes();
const capabilities = useLoad(signal => business.list('governance/delegable-capabilities/', capability, { query: { page_size: 100 }, signal }));
const list = useList((page, signal) => business.list('governance/grants/', grant, { query: { page }, signal }));
const describe = (code: string) => capabilities.data.value?.results.find(item => item.code === code)?.description ?? code;
const delegable = computed(() => (capabilities.data.value?.results ?? []).filter(item => item.is_delegable).map(item => ({ value: item.code, label: item.description })));
const form = reactive({ account: '', code: '', scope: '', until: '' }); const version = ref(0);
const global = computed(() => form.code === 'publications.highlight');
const creation = useAction(); const ending = useAction(); const selected = ref<Infer<typeof grant> | null>(null);
const active = (item: Infer<typeof grant>) => !item.ended_at && (!item.valid_until || Date.parse(item.valid_until) > Date.now());
async function add() {
  const missing: Record<string, string> = {}; const until = form.until.trim();
  if (!form.account) missing.account_id = 'Busca y elige a una persona.'; if (!form.code) missing.capability_code = 'Elige una función.'; if (!global.value && !form.scope) missing.academic_scope_id = 'Elige el ámbito.';
  if (until && (!/^\d{4}-\d{2}-\d{2}$/.test(until) || Number.isNaN(Date.parse(until + 'T23:59:59Z')))) missing.valid_until = 'Usa año-mes-día.';
  if (Object.keys(missing).length) { creation.errors.value = missing; return; }
  // Termina al cerrar ese día en Cuba, sin depender de la zona del navegador.
  const done = await creation.run(() => business.create('governance/grants/', grant, { account_id: form.account, capability_code: form.code, scope_kind: global.value ? 'global' : 'academic', academic_scope_id: global.value ? null : form.scope, organization_id: null, parent_grant_id: null, valid_until: until ? new Date(Date.parse(until + 'T00:00:00Z') + 28 * 3_600_000).toISOString() : null }), { title: 'Autorización concedida', message: 'La persona no puede delegarla a su vez.' });
  if (done) { Object.assign(form, { account: '', until: '' }); version.value++; await list.reload(); }
}
async function end(reason: string) {
  const id = selected.value!.id;
  if (await ending.run(() => business.act(`governance/grants/${id}/end/`, grant, { reason }), { title: 'Autorización retirada', message: 'Dejó de tener efecto de inmediato.' })) await list.reload();
  selected.value = null;
}
</script>

<template>
  <div class="stack"><ActionNotice :notice="ending.notice.value" /><AsyncState :loading="list.loading.value" :problem="list.problem.value" :has-data="!!list.data.value" :empty="!list.items.value.length" empty-title="No hay autorizaciones." @retry="list.reload"><ul class="record-list"><li v-for="item in list.items.value" :key="item.id"><div class="record-head"><strong>{{ describe(item.capability_code) }}</strong><StatusBadge :label="active(item) ? 'Vigente' : 'Terminada'" :tone="active(item) ? 'success' : 'neutral'" /></div><p class="muted">{{ item.scope_kind === 'organization' ? 'Organización' : nameOf(item.academic_scope_id) }} · {{ item.valid_until ? `hasta el ${day(item.valid_until)}` : 'sin fecha de fin' }}</p><p class="muted">Cuenta <code class="id-code">{{ item.account_id }}</code></p><p v-if="!item.parent_grant_id" class="muted">Autorización inicial: se administra desde el servidor.</p><p v-if="item.end_reason" class="preserve"><strong>Motivo:</strong> {{ item.end_reason }}</p><BaseButton v-if="item.parent_grant_id && active(item)" label="Retirar" variant="text" size="small" @click="ending.clear(); selected = item" /></li></ul><PagerNav v-model:page="list.page.value" :pages="list.pages.value" /></AsyncState>
    <form v-if="delegable.length" class="long-form" novalidate @submit.prevent="add"><section><h2>Delegar una función</h2><ActionNotice :notice="creation.notice.value" /><AccountPicker :key="version" v-model="form.account" label="Persona" :error="creation.errors.value.account_id" /><SelectField v-model="form.code" label="Función" :options="delegable" required :error="creation.errors.value.capability_code" /><SelectField v-if="!global" v-model="form.scope" label="Ámbito" :options="options" required :error="creation.errors.value.academic_scope_id" /><TextField v-model="form.until" label="Último día" hint="Opcional. Año-mes-día." maxlength="10" :error="creation.errors.value.valid_until" /><div class="form-actions"><BaseButton type="submit" label="Conceder autorización" :loading="creation.busy.value" /></div></section></form>
    <ConfirmDialog v-if="selected" :model-value="true" title="¿Retirar esta autorización?" description="Lo que la persona ya decidió se conserva." action="Retirar" danger reason="Motivo" :busy="ending.busy.value" @update:model-value="selected = null" @confirm="end" /></div>
</template>
