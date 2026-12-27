<script setup lang="ts">
import { reactive, ref } from 'vue';
import { RouterLink } from 'vue-router';
import BaseButton from '../../components/BaseButton.vue';
import SelectField from '../../components/SelectField.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import TextAreaField from '../../components/TextAreaField.vue';
import TextField from '../../components/TextField.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import CatalogPicker from '../shared/CatalogPicker.vue';
import PageHeading from '../shared/PageHeading.vue';
import PagerNav from '../shared/PagerNav.vue';
import SpaceLayout from '../space/SpaceLayout.vue';
import { business } from '../../api/business.ts';
import { organizationVerification } from '../../api/contracts.ts';
import { day, organizationKinds, reviewStates } from '../shared/labels.ts';
import { optional, useAction, useList } from '../shared/loading.ts';
import { useIdentity } from '../identity/context.ts';
const { session } = useIdentity();
const { data, items, problem, loading, page, pages, reload } = useList((number, signal) => business.list('me/organization-requests/', organizationVerification, { query: { page: number }, signal }));
const { busy, notice, errors, run } = useAction();
const open = ref(false);
const form = reactive({ name: '', kind: '', institution: null as { id: string; name: string } | null, description: '', evidence: '' });
async function send() {
  if (!form.kind) { errors.value = { kind: 'Elige el tipo de entidad.' }; return; }
  const sent = await run(() => business.create('me/organization-requests/', organizationVerification, { name: form.name.trim(), kind: form.kind, institution_id: form.institution?.id ?? null, description: optional(form.description), evidence_reference: optional(form.evidence) }), { title: 'Solicitud enviada', message: 'Al aprobarse, quedarás como primera persona representante.' });
  if (sent) { open.value = false; Object.assign(form, { name: '', kind: '', institution: null, description: '', evidence: '' }); await reload(); }
}
</script>

<template>
  <SpaceLayout><PageHeading eyebrow="ORGANIZACIONES" title="Actúa por tu entidad." lead="Las organizaciones verificadas consultan la bolsa y publican a su nombre."><BaseButton v-if="!open" label="Registrar una organización" icon="mas" @click="open = true" /></PageHeading>
    <section v-if="session.state.access?.organization_contexts.length" class="block"><h2>Las que representas</h2><ul class="record-list"><li v-for="item in session.state.access.organization_contexts" :key="item.representation_id"><div class="record-head"><strong>{{ item.name }}</strong><RouterLink :to="`/organizaciones/${item.organization_id}/gestion`">Gestionar</RouterLink></div></li></ul></section>
    <ActionNotice :notice="notice" />
    <form v-if="open" class="long-form" novalidate @submit.prevent="send"><section><h2>Datos de la entidad</h2>
      <TextField v-model="form.name" label="Nombre" required maxlength="200" :error="errors.name" /><SelectField v-model="form.kind" label="Tipo" :options="organizationKinds" required :error="errors.kind" />
      <CatalogPicker v-model="form.institution" kind="institutions" label="Institución relacionada" hint="Opcional." :error="errors.institution_id" /><TextAreaField v-model="form.description" label="Descripción pública" maxlength="5000" :error="errors.description" />
      <TextAreaField v-model="form.evidence" label="Cómo comprobar la entidad y tu representación" hint="Registro, cargo o a quién consultar. No escribas números de identidad." maxlength="5000" :error="errors.evidence_reference" />
      <div class="form-actions"><BaseButton label="Cancelar" variant="secondary" @click="open = false" /><BaseButton type="submit" label="Enviar solicitud" :loading="busy" /></div></section></form>
    <section class="block"><h2>Tus solicitudes</h2><AsyncState :loading="loading" :problem="problem" :has-data="!!data" :empty="!items.length" empty-title="No has enviado solicitudes." @retry="reload">
      <ul class="record-list"><li v-for="item in items" :key="item.id"><div class="record-head"><strong>Solicitud del {{ day(item.created_at) }}</strong><StatusBadge :label="reviewStates[item.status].label" :tone="reviewStates[item.status].tone" /></div><p v-if="item.decision_reason" class="preserve">{{ item.decision_reason }}</p></li></ul><PagerNav v-model:page="page" :pages="pages" />
    </AsyncState></section>
  </SpaceLayout>
</template>
