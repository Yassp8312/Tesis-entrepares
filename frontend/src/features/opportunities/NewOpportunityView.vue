<script setup lang="ts">
import { computed } from 'vue';
import { RouterLink, useRouter } from 'vue-router';
import ActionNotice from '../shared/ActionNotice.vue';
import PageHeading from '../shared/PageHeading.vue';
import OrganizationTabs from '../organizations/OrganizationTabs.vue';
import SpaceLayout from '../space/SpaceLayout.vue';
import OpportunityForm from './OpportunityForm.vue';
import type { JsonValue } from '../../api/client.ts';
import { business } from '../../api/business.ts';
import { opportunityManaged } from '../../api/contracts.ts';
import { useAction } from '../shared/loading.ts';
import { managedPaths } from '../shared/managed.ts';
import type { FieldErrors } from '../shared/problems.ts';
const props = defineProps<{ organizationId?: string }>();
const paths = computed(() => managedPaths('opportunities', props.organizationId));
const router = useRouter();
const { busy, notice, errors, run } = useAction();
function invalid(value: FieldErrors) { errors.value = value; notice.value = { title: 'Revisa los datos', message: 'Corrige los campos indicados.', tone: 'danger' }; }
async function publish(body: Record<string, JsonValue>) {
  const created = await run(() => business.create(paths.value.api, opportunityManaged, body));
  if (created) await router.replace(`${paths.value.page}/${created.id}`);
}
</script>

<template>
  <SpaceLayout><OrganizationTabs v-if="organizationId" :organization-id="organizationId" />
    <RouterLink class="text-link" :to="paths.page">← Volver a la lista</RouterLink>
    <PageHeading eyebrow="NUEVA OPORTUNIDAD" title="¿Qué te falta para avanzar?" :lead="organizationId ? 'Se publicará a nombre de la organización.' : 'Se publicará a título personal y estará abierta un mes.'" />
    <OpportunityForm :errors="errors" :busy="busy" action="Publicar oportunidad" @submit="publish" @invalid="invalid"><ActionNotice :notice="notice" /></OpportunityForm>
  </SpaceLayout>
</template>
