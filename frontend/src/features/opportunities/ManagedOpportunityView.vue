<script setup lang="ts">
import { computed, ref } from 'vue';
import { RouterLink } from 'vue-router';
import BaseButton from '../../components/BaseButton.vue';
import InlineNotice from '../../components/InlineNotice.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import ConfirmDialog from '../shared/ConfirmDialog.vue';
import PageHeading from '../shared/PageHeading.vue';
import OrganizationTabs from '../organizations/OrganizationTabs.vue';
import SpaceLayout from '../space/SpaceLayout.vue';
import OpportunityForm from './OpportunityForm.vue';
import type { JsonValue } from '../../api/client.ts';
import { business } from '../../api/business.ts';
import { lifecycleEvent, opportunityManaged } from '../../api/contracts.ts';
import { day, lastDay, lifecycleEvents, lifecycles, visibilities } from '../shared/labels.ts';
import { useAction, useLoad } from '../shared/loading.ts';
import { managedPaths } from '../shared/managed.ts';
import type { FieldErrors } from '../shared/problems.ts';
const props = defineProps<{ id: string; organizationId?: string }>();
const paths = computed(() => managedPaths('opportunities', props.organizationId));
const url = computed(() => `${paths.value.api}${props.id}/`);
const { data, problem, loading, reload } = useLoad(signal => business.get(url.value, opportunityManaged, { signal }), [url]);
const history = useLoad(signal => business.list(`${url.value}history/`, lifecycleEvent, { query: { page_size: 100 }, signal }), [url]);
const { busy, notice, errors, run } = useAction();
type Transition = 'close' | 'extend' | 'reactivate';
const dialogs: Record<Transition, { title: string; text: string; action: string; done: string }> = {
  close: { title: '¿Cerrar esta oportunidad?', text: 'Dejará de mostrarse al público. Conservarás el registro y podrás reactivarla cuando quieras.', action: 'Cerrar oportunidad', done: 'La oportunidad se cerró.' },
  extend: { title: '¿Extender un mes?', text: 'La nueva fecha se cuenta desde hoy, no desde el vencimiento actual.', action: 'Extender un mes', done: 'La vigencia se extendió un mes desde hoy.' },
  reactivate: { title: '¿Reactivar esta oportunidad?', text: 'Volverá a mostrarse al público durante un mes a partir de hoy.', action: 'Reactivar', done: 'La oportunidad vuelve a estar abierta.' },
};
const pending = ref<Transition | null>(null);
const editing = ref(false);
async function change() {
  const name = pending.value; if (!name || !data.value) return;
  const version = data.value.row_version;
  const result = await run(() => business.act(`${url.value}${name}/`, opportunityManaged, { expected_version: version }), { title: 'Listo', message: dialogs[name].done });
  if (result) { data.value = result; void history.reload(); }
  pending.value = null;
}
async function save(body: Record<string, JsonValue>) {
  const version = data.value!.row_version;
  const result = await run(() => business.patch(url.value, opportunityManaged, { ...body, expected_version: version }), { title: 'Cambios guardados', message: 'La oportunidad se actualizó.' });
  if (result) { data.value = result; editing.value = false; }
}
function invalid(value: FieldErrors) { errors.value = value; notice.value = { title: 'Revisa los datos', message: 'Corrige los campos indicados.', tone: 'danger' }; }
</script>

<template>
  <SpaceLayout><OrganizationTabs v-if="organizationId" :organization-id="organizationId" />
    <RouterLink class="text-link" :to="paths.page">← Volver a la lista</RouterLink>
    <AsyncState :loading="loading" :problem="problem" :has-data="!!data" @retry="reload">
      <template v-if="data">
        <PageHeading eyebrow="GESTIONAR OPORTUNIDAD" :title="data.title"><RouterLink v-if="data.lifecycle === 'active' && data.visibility === 'visible'" class="text-link" :to="`/oportunidades/${data.id}`">Ver como visitante</RouterLink></PageHeading>
        <ActionNotice v-if="!editing" :notice="notice" />
        <BaseButton v-if="notice?.title === 'Hay una versión más reciente'" label="Cargar la versión actual" variant="secondary" size="small" @click="editing = false; reload()" />
        <div class="badge-row"><StatusBadge :label="lifecycles[data.lifecycle].label" :tone="lifecycles[data.lifecycle].tone" /><span class="muted">{{ data.lifecycle === 'active' ? 'Abierta hasta el' : 'Vigencia hasta el' }} {{ lastDay(data.expires_at) }}</span></div>
        <InlineNotice v-if="data.visibility !== 'visible'" :title="visibilities[data.visibility].label" message="El público no la ve. Si tienes una medida asociada, puedes pedir su revisión en «Reportes y medidas»." tone="warning" />
        <div v-if="!editing" class="button-row">
          <BaseButton v-if="data.visibility !== 'removed'" label="Editar" variant="secondary" icon="editar" @click="editing = true; notice = null" />
          <template v-if="data.visibility !== 'removed'"><BaseButton v-if="data.lifecycle === 'active' && data.visibility === 'visible'" label="Extender un mes" variant="secondary" icon="renovar" @click="pending = 'extend'" /><BaseButton v-if="data.lifecycle === 'active'" label="Cerrar" variant="secondary" @click="pending = 'close'" /><BaseButton v-if="data.lifecycle !== 'active' && data.visibility === 'visible'" label="Reactivar" icon="renovar" @click="pending = 'reactivate'" /></template>
        </div>
        <OpportunityForm v-if="editing" :key="data.row_version" :initial="data" :errors="errors" :busy="busy" action="Guardar cambios" @submit="save" @invalid="invalid"><ActionNotice :notice="notice" /><BaseButton label="Descartar cambios" variant="text" size="small" @click="editing = false; notice = null" /></OpportunityForm>
        <section class="block"><h2>Historial de vigencia</h2><ol v-if="history.data.value" class="record-list record-list--tight"><li v-for="item in history.data.value.results" :key="item.id"><strong>{{ lifecycleEvents[item.event_kind] }}</strong><span class="muted">{{ day(item.created_at) }} · vigencia hasta el {{ lastDay(item.new_expires_at) }}</span></li></ol></section>
        <ConfirmDialog v-if="pending" :model-value="true" :title="dialogs[pending].title" :description="dialogs[pending].text" :action="dialogs[pending].action" :busy="busy" @update:model-value="pending = null" @confirm="change" />
      </template>
    </AsyncState>
  </SpaceLayout>
</template>
