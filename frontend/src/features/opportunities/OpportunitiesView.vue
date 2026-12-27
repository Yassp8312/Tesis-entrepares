<script setup lang="ts">
import { reactive, ref } from 'vue';
import { RouterLink } from 'vue-router';
import ActionLink from '../../components/ActionLink.vue';
import BaseButton from '../../components/BaseButton.vue';
import BrandIcon from '../../components/BrandIcon.vue';
import SelectField from '../../components/SelectField.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import TextField from '../../components/TextField.vue';
import AsyncState from '../shared/AsyncState.vue';
import PageHeading from '../shared/PageHeading.vue';
import PagerNav from '../shared/PagerNav.vue';
import { business } from '../../api/business.ts';
import { opportunityPublic } from '../../api/contracts.ts';
import { amount, newsIndex, ownerLabel, summary } from '../shared/labels.ts';
import { useList } from '../shared/loading.ts';
const form = reactive({ q: '', area: '', funded: '' });
const applied = ref<Record<string, string>>({});
const { data, items, problem, loading, page, pages, reload } = useList((number, signal) => business.list('opportunities/', opportunityPublic, { query: { ...applied.value, page: number }, signal }), [applied]);
function search() { applied.value = { q: form.q.trim(), area: form.area.trim(), funded: form.funded }; }
</script>

<template>
  <div class="container page">
    <PageHeading eyebrow="OPORTUNIDADES DE COLABORACIÓN" title="Proyectos con espacio para ti." lead="Conoce qué buscan, qué ofrecen y con quién puedes contactar."><ActionLink to="/mis-oportunidades/nueva" label="Publicar una oportunidad" icon="mas" /></PageHeading>
    <form class="search-bar" role="search" @submit.prevent="search"><div class="search-grid search-grid--three">
      <TextField v-model="form.q" type="search" label="Buscar" maxlength="200" /><TextField v-model="form.area" label="Área" maxlength="150" />
      <SelectField v-model="form.funded" label="Financiación" placeholder="Todas" :options="[{ value: 'true', label: 'Con financiación' }, { value: 'false', label: 'Sin financiación' }]" />
    </div><div class="search-actions search-actions--end"><BaseButton type="submit" label="Buscar oportunidades" icon="buscar" /></div></form>
    <AsyncState :loading="loading" :problem="problem" :has-data="!!data" :empty="!items.length" empty-title="No hay oportunidades con esos criterios." empty-message="Prueba otra búsqueda o publica la tuya." @retry="reload">
      <ol class="editorial-list">
        <li v-for="(item, index) in items" :key="item.id">
          <span class="list-number" aria-hidden="true">{{ newsIndex(index, page) }}</span>
          <div><p class="eyebrow">{{ item.area }}</p><h2 class="item-title"><RouterLink :to="`/oportunidades/${item.id}`">{{ item.title }}</RouterLink></h2><p>{{ summary(item.description) }}</p>
            <p class="item-needs">Buscamos: {{ item.needs.slice(0, 3).map(need => summary(need.description, 60)).join(' · ') }}</p>
            <div class="badge-row"><StatusBadge v-if="item.is_highlighted" label="Destacada" tone="warning" /><StatusBadge v-if="item.funding" :label="`Financiación estimada · ${amount(item.funding)}`" tone="success" /><StatusBadge v-else label="Sin financiación" /><span class="muted">{{ ownerLabel(item.owner) }}</span></div></div>
          <RouterLink :to="`/oportunidades/${item.id}`" :aria-label="`Abrir ${item.title}`"><BrandIcon name="flecha" /></RouterLink>
        </li>
      </ol><PagerNav v-model:page="page" :pages="pages" />
    </AsyncState>
  </div>
</template>
