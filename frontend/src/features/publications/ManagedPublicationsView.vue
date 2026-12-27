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
import { publicationManaged } from '../../api/contracts.ts';
import { day, visibilities } from '../shared/labels.ts';
import { useList } from '../shared/loading.ts';
import { managedPaths } from '../shared/managed.ts';
import { isCode } from '../shared/problems.ts';
const props = defineProps<{ organizationId?: string }>();
const paths = computed(() => managedPaths('publications', props.organizationId));
const { data, items, problem, failure, loading, page, pages, reload } = useList((number, signal) => business.list(paths.value.api, publicationManaged, { query: { page: number }, signal }), [paths]);
const unverified = computed(() => !props.organizationId && isCode(failure.value, 'FORBIDDEN'));
</script>

<template>
  <SpaceLayout><OrganizationTabs v-if="organizationId" :organization-id="organizationId" />
    <PageHeading :eyebrow="organizationId ? 'NOVEDADES DE LA ORGANIZACIÓN' : 'MIS NOVEDADES'" title="Lo que has compartido."><ActionLink v-if="!unverified" :to="`${paths.page}/nueva`" label="Publicar" icon="mas" /></PageHeading>
    <div v-if="unverified" class="async-empty"><h2>Primero, tu verificación.</h2><p>Para publicar a título personal necesitas verificar tu cuenta.</p><ActionLink to="/mi-verificacion" label="Solicitar verificación" /></div>
    <AsyncState v-else :loading="loading" :problem="problem" :has-data="!!data" :empty="!items.length" empty-title="Todavía no hay publicaciones." @retry="reload">
      <ul class="record-list"><li v-for="item in items" :key="item.id"><div class="record-head"><h2><RouterLink :to="`${paths.page}/${item.id}`">{{ item.title }}</RouterLink></h2><StatusBadge :label="item.status === 'published' ? 'Publicada' : 'Retirada'" :tone="item.status === 'published' ? 'success' : 'neutral'" /></div><p class="muted">{{ item.kind === 'event' ? 'Evento' : 'Novedad' }} · {{ day(item.published_at) }}</p><StatusBadge v-if="item.visibility !== 'visible'" :label="visibilities[item.visibility].label" tone="danger" /></li></ul>
      <PagerNav v-model:page="page" :pages="pages" />
    </AsyncState>
  </SpaceLayout>
</template>
