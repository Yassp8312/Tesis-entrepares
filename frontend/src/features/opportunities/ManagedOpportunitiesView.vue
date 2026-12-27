<script setup lang="ts">
import { computed } from 'vue';
import { RouterLink } from 'vue-router';
import ActionLink from '../../components/ActionLink.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import AsyncState from '../shared/AsyncState.vue';
import PageHeading from '../shared/PageHeading.vue';
import PagerNav from '../shared/PagerNav.vue';
import OrganizationTabs from '../organizations/OrganizationTabs.vue';
import SpaceLayout from '../space/SpaceLayout.vue';
import { business } from '../../api/business.ts';
import { opportunityManaged } from '../../api/contracts.ts';
import { lastDay, lifecycles, visibilities } from '../shared/labels.ts';
import { useList } from '../shared/loading.ts';
import { managedPaths } from '../shared/managed.ts';
import { isCode } from '../shared/problems.ts';
const props = defineProps<{ organizationId?: string }>();
const paths = computed(() => managedPaths('opportunities', props.organizationId));
const { data, items, problem, failure, loading, page, pages, reload } = useList((number, signal) => business.list(paths.value.api, opportunityManaged, { query: { page: number }, signal }), [paths]);
const unverified = computed(() => !props.organizationId && isCode(failure.value, 'FORBIDDEN'));
</script>

<template>
  <SpaceLayout>
    <OrganizationTabs v-if="organizationId" :organization-id="organizationId" />
    <PageHeading :eyebrow="organizationId ? 'OPORTUNIDADES DE LA ORGANIZACIÓN' : 'MIS OPORTUNIDADES'" title="Lo que estás buscando." lead="Cada oportunidad se muestra durante un mes. Puedes extenderla, cerrarla o reactivarla."><ActionLink v-if="!unverified" :to="`${paths.page}/nueva`" label="Publicar" icon="mas" /></PageHeading>
    <div v-if="unverified" class="async-empty"><h2>Primero, tu verificación.</h2><p>Para publicar a título personal necesitas verificar tu cuenta.</p><ActionLink to="/mi-verificacion" label="Solicitar verificación" /></div>
    <AsyncState v-else :loading="loading" :problem="problem" :has-data="!!data" :empty="!items.length" empty-title="Todavía no hay oportunidades publicadas." @retry="reload">
      <ul class="record-list"><li v-for="item in items" :key="item.id">
        <div class="record-head"><h2><RouterLink :to="`${paths.page}/${item.id}`">{{ item.title }}</RouterLink></h2><StatusBadge :label="lifecycles[item.lifecycle].label" :tone="lifecycles[item.lifecycle].tone" /></div>
        <p class="muted">{{ item.lifecycle === 'active' ? 'Abierta hasta el' : 'Vigencia hasta el' }} {{ lastDay(item.expires_at) }}</p>
        <StatusBadge v-if="item.visibility !== 'visible'" :label="visibilities[item.visibility].label" tone="danger" />
      </li></ul><PagerNav v-model:page="page" :pages="pages" />
    </AsyncState>
  </SpaceLayout>
</template>
