<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import TextAreaField from '../../components/TextAreaField.vue';
import TextField from '../../components/TextField.vue';
import AccountPicker from '../shared/AccountPicker.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import ConfirmDialog from '../shared/ConfirmDialog.vue';
import PageHeading from '../shared/PageHeading.vue';
import PagerNav from '../shared/PagerNav.vue';
import SpaceLayout from '../space/SpaceLayout.vue';
import OrganizationTabs from './OrganizationTabs.vue';
import { business } from '../../api/business.ts';
import { organizationManaged, representation } from '../../api/contracts.ts';
import { day, find, organizationKinds } from '../shared/labels.ts';
import { optional, useAction, useList, useLoad } from '../shared/loading.ts';
import { useIdentity } from '../identity/context.ts';
const props = defineProps<{ organizationId: string }>();
const { session } = useIdentity();
const base = computed(() => `organizations/${props.organizationId}/`);
const { data, problem, loading, reload } = useLoad(signal => business.get(`${base.value}manage/`, organizationManaged, { signal }), [base]);
const people = useList((number, signal) => business.list(`${base.value}representatives/`, representation, { query: { page: number }, signal }), [base]);
const form = reactive({ name: '', description: '' });
watch(data, value => { if (value) Object.assign(form, { name: value.name, description: value.description ?? '' }); });
const details = useAction(); const members = useAction();
const account = ref(''); const revoking = ref<string | null>(null); const picker = ref(0);
async function save() {
  const saved = await details.run(() => business.patch(`${base.value}manage/`, organizationManaged, { name: form.name.trim(), description: optional(form.description), expected_updated_at: data.value!.updated_at }), { title: 'Datos guardados', message: 'La información pública se actualizó.' });
  if (saved) data.value = saved;
}
async function designate() {
  if (!account.value) { members.errors.value = { account_id: 'Busca y elige a una persona.' }; return; }
  if (await members.run(() => business.create(`${base.value}representatives/`, representation, { account_id: account.value }), { title: 'Representante añadido', message: 'Ya puede actuar por la organización.' })) { account.value = ''; picker.value++; await people.reload(); }
}
async function revoke(reason: string) {
  const id = revoking.value!;
  if (await members.run(() => business.act(`${base.value}representatives/${id}/revoke/`, representation, { reason }), { title: 'Representación retirada', message: 'La persona ya no puede actuar por la organización.' })) { await people.reload(); if (people.items.value.find(item => item.id === id)?.account_id === session.state.account?.id) void session.refresh(); }
  revoking.value = null;
}
</script>

<template>
  <SpaceLayout><OrganizationTabs :organization-id="organizationId" />
    <AsyncState :loading="loading" :problem="problem" :has-data="!!data" @retry="reload"><template v-if="data">
      <PageHeading eyebrow="GESTIONAR ORGANIZACIÓN" :title="data.name"><StatusBadge v-if="data.verified" label="Organización verificada" tone="info" icon="verificado" /></PageHeading><p class="muted">{{ find(organizationKinds, data.kind) }}</p>
      <form class="long-form" novalidate @submit.prevent="save"><section><h2>Información pública</h2><ActionNotice :notice="details.notice.value" /><TextField v-model="form.name" label="Nombre" required maxlength="200" :error="details.errors.value.name" /><TextAreaField v-model="form.description" label="Descripción" maxlength="5000" :error="details.errors.value.description" /><div class="form-actions"><BaseButton type="submit" label="Guardar cambios" :loading="details.busy.value" /></div></section></form>
      <section class="block"><h2>Representantes</h2><p class="muted">Cada persona usa su propia cuenta. Siempre debe quedar al menos una.</p><ActionNotice :notice="members.notice.value" />
        <AsyncState :loading="people.loading.value" :problem="people.problem.value" :has-data="!!people.data.value" @retry="people.reload"><ul class="record-list"><li v-for="item in people.items.value" :key="item.id"><div class="record-head"><span><strong>{{ item.account_id === session.state.account?.id ? 'Tú' : 'Representante' }}</strong><code class="id-code">{{ item.account_id }}</code></span><StatusBadge :label="item.revoked_at ? 'Retirada' : 'Vigente'" :tone="item.revoked_at ? 'neutral' : 'success'" /></div><p class="muted">Desde el {{ day(item.created_at) }}<template v-if="item.revoked_at"> · hasta el {{ day(item.revoked_at) }}</template></p><BaseButton v-if="!item.revoked_at" label="Retirar representación" variant="text" size="small" @click="revoking = item.id" /></li></ul><PagerNav v-model:page="people.page.value" :pages="people.pages.value" /></AsyncState>
        <form class="row-card" novalidate @submit.prevent="designate"><AccountPicker :key="picker" v-model="account" label="Añadir representante" :organization-id="organizationId" :error="members.errors.value.account_id" /><div><BaseButton type="submit" label="Añadir" :loading="members.busy.value" /></div></form></section>
      <ConfirmDialog v-if="revoking" :model-value="true" title="¿Retirar esta representación?" description="La persona dejará de actuar por la organización. Lo publicado se conserva." action="Retirar" danger reason="Motivo" :busy="members.busy.value" @update:model-value="revoking = null" @confirm="revoke" />
    </template></AsyncState>
  </SpaceLayout>
</template>
