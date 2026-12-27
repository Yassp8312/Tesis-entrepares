<script setup lang="ts">
import { computed, ref } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import InlineNotice from '../../components/InlineNotice.vue';
import SelectField from '../../components/SelectField.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import TextAreaField from '../../components/TextAreaField.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import PageHeading from '../shared/PageHeading.vue';
import PagerNav from '../shared/PagerNav.vue';
import SpaceLayout from '../space/SpaceLayout.vue';
import { business } from '../../api/business.ts';
import { ownVerification, scope } from '../../api/contracts.ts';
import { day, find, reviewStates, scopeKinds } from '../shared/labels.ts';
import { optional, useAction, useList, useLoad } from '../shared/loading.ts';
import { useIdentity } from '../identity/context.ts';
const { session } = useIdentity();
const { data, items, problem, loading, page, pages, reload } = useList((number, signal) => business.list('me/verifications/', ownVerification, { query: { page: number }, signal }));
const scopes = useLoad(signal => business.list('catalog/academic-scopes/', scope, { query: { page_size: 100 }, signal }));
const options = computed(() => (scopes.data.value?.results ?? []).map(item => ({ value: item.id, label: `${item.name} · ${find(scopeKinds, item.kind)}` })));
const nameOf = (id: string | null) => scopes.data.value?.results.find(item => item.id === id)?.name ?? 'Ámbito académico';
const selected = ref('');
const evidence = ref('');
const { busy, notice, errors, run } = useAction();
const pending = computed(() => items.value.some(item => item.status === 'pending'));
const verified = computed(() => session.state.account?.personal_verified || items.value.some(item => item.status === 'approved'));
async function send() {
  if (!selected.value) { errors.value = { academic_scope_id: 'Elige quién puede revisar tu solicitud.' }; return; }
  const sent = await run(() => business.create('me/verifications/', ownVerification, { academic_scope_id: selected.value, evidence_reference: optional(evidence.value) }), { title: 'Solicitud enviada', message: 'Una persona autorizada de ese ámbito la revisará.' });
  if (sent) { evidence.value = ''; selected.value = ''; await reload(); }
}
</script>

<template>
  <SpaceLayout>
    <PageHeading eyebrow="VERIFICACIÓN PERSONAL" title="Un respaldo que abre la bolsa." lead="Con la verificación puedes consultar perfiles, publicar y reportar contenido. No certifica tus méritos." />
    <InlineNotice v-if="verified" title="Tu cuenta está verificada" message="Conservas este acceso aunque cambies de institución o pierdas tu correo institucional." tone="success" />
    <AsyncState :loading="loading" :problem="problem" :has-data="!!data" @retry="reload">
      <form v-if="!verified && !pending" class="long-form" novalidate @submit.prevent="send">
        <section><h2>Solicitar revisión</h2>
          <p class="muted">Si confirmas un correo institucional reconocido desde «Mi cuenta», la verificación es automática. Si no tienes uno, pide una revisión.</p>
          <ActionNotice :notice="notice" />
          <SelectField v-model="selected" label="Facultad o institución que puede acreditarte" :options="options" required :error="errors.academic_scope_id" />
          <TextAreaField v-model="evidence" label="Cómo pueden comprobarlo" hint="Grupo, año, número de expediente o a quién consultar. Solo lo ve quien revisa." :error="errors.evidence_reference" maxlength="5000" />
          <div class="form-actions"><BaseButton type="submit" label="Solicitar verificación" :loading="busy" /></div>
        </section>
      </form>
      <ActionNotice v-else :notice="notice" />
      <section v-if="items.length" class="block"><h2>Tus solicitudes</h2>
        <ul class="record-list"><li v-for="item in items" :key="item.id">
          <div class="record-head"><strong>{{ item.method === 'manual' ? nameOf(item.academic_scope_id) : 'Correo institucional' }}</strong><StatusBadge :label="reviewStates[item.status].label" :tone="reviewStates[item.status].tone" /></div>
          <p class="muted">Enviada el {{ day(item.created_at) }}<template v-if="item.decided_at"> · Resuelta el {{ day(item.decided_at) }}</template></p>
          <p v-if="item.decision_reason && item.method === 'manual'" class="preserve">{{ item.decision_reason }}</p>
        </li></ul><PagerNav v-model:page="page" :pages="pages" /></section>
    </AsyncState>
  </SpaceLayout>
</template>
