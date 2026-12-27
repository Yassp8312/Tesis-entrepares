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
import PublicationForm from './PublicationForm.vue';
import type { JsonValue } from '../../api/client.ts';
import { business } from '../../api/business.ts';
import { publicationManaged } from '../../api/contracts.ts';
import { eventModes, eventWhen, find, visibilities } from '../shared/labels.ts';
import { useAction, useLoad } from '../shared/loading.ts';
import { managedPaths } from '../shared/managed.ts';
import type { FieldErrors } from '../shared/problems.ts';
const props = defineProps<{ id: string; organizationId?: string }>();
const paths = computed(() => managedPaths('publications', props.organizationId));
const url = computed(() => `${paths.value.api}${props.id}/`);
const { data, problem, loading, reload } = useLoad(signal => business.get(url.value, publicationManaged, { signal }), [url]);
const { busy, notice, errors, run } = useAction();
const editing = ref(false); const withdrawing = ref(false);
async function save(body: Record<string, JsonValue>) {
  const version = data.value!.row_version;
  const result = await run(() => business.put(url.value, publicationManaged, { ...body, expected_version: version }), { title: 'Cambios guardados', message: 'La publicación se actualizó.' });
  if (result) { data.value = result; editing.value = false; }
}
async function withdraw() {
  const version = data.value!.row_version;
  const result = await run(() => business.act(`${url.value}withdraw/`, publicationManaged, { expected_version: version }), { title: 'Publicación retirada', message: 'Ya no se muestra al público. Conservas el registro.' });
  if (result) data.value = result; withdrawing.value = false;
}
function invalid(value: FieldErrors) { errors.value = value; notice.value = { title: 'Revisa los datos', message: 'Corrige los campos indicados.', tone: 'danger' }; }
</script>

<template>
  <SpaceLayout><OrganizationTabs v-if="organizationId" :organization-id="organizationId" /><RouterLink class="text-link" :to="paths.page">← Volver a la lista</RouterLink>
    <AsyncState :loading="loading" :problem="problem" :has-data="!!data" @retry="reload"><template v-if="data">
      <PageHeading eyebrow="GESTIONAR PUBLICACIÓN" :title="data.title"><RouterLink v-if="data.status === 'published' && data.visibility === 'visible'" class="text-link" :to="`/novedades/${data.id}`">Ver como visitante</RouterLink></PageHeading>
      <ActionNotice v-if="!editing" :notice="notice" /><BaseButton v-if="notice?.title === 'Hay una versión más reciente'" label="Cargar la versión actual" variant="secondary" size="small" @click="editing = false; reload()" />
      <div class="badge-row"><StatusBadge :label="data.status === 'published' ? 'Publicada' : 'Retirada'" :tone="data.status === 'published' ? 'success' : 'neutral'" /></div>
      <InlineNotice v-if="data.visibility !== 'visible'" :title="visibilities[data.visibility].label" message="El público no la ve. Si tienes una medida asociada, puedes pedir su revisión en «Reportes y medidas»." tone="warning" />
      <template v-if="!editing"><p v-if="data.event" class="item-needs">{{ eventWhen(data.event) }} · {{ find(eventModes, data.event.mode) }}</p><p class="preserve body-text">{{ data.body }}</p>
        <div v-if="data.status === 'published' && data.visibility !== 'removed'" class="button-row"><BaseButton label="Editar" variant="secondary" icon="editar" @click="editing = true; notice = null" /><BaseButton label="Retirar" variant="secondary" @click="withdrawing = true" /></div></template>
      <PublicationForm v-else :key="data.row_version" :initial="data" :errors="errors" :busy="busy" action="Guardar cambios" @submit="save" @invalid="invalid"><ActionNotice :notice="notice" /><BaseButton label="Descartar cambios" variant="text" size="small" @click="editing = false; notice = null" /></PublicationForm>
      <ConfirmDialog v-model="withdrawing" title="¿Retirar esta publicación?" description="Dejará de mostrarse y no podrás volver a publicarla desde aquí. Tendrías que crear una nueva." action="Retirar publicación" danger :busy="busy" @confirm="withdraw" />
    </template></AsyncState>
  </SpaceLayout>
</template>
