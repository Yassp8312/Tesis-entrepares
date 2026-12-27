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
import { publicationPublic } from '../../api/contracts.ts';
import { day, eventModes, eventWhen, find, newsIndex, ownerLabel, summary } from '../shared/labels.ts';
import { useList } from '../shared/loading.ts';
const form = reactive({ q: '', kind: '' });
const applied = ref<Record<string, string>>({});
const { data, items, problem, loading, page, pages, reload } = useList((number, signal) => business.list('publications/', publicationPublic, { query: { ...applied.value, page: number }, signal }), [applied]);
function search() { applied.value = { q: form.q.trim(), kind: form.kind }; }
</script>

<template>
  <div class="container page">
    <PageHeading eyebrow="NOVEDADES Y EVENTOS" title="Lo que avanza, se comparte." lead="Resultados, convocatorias y encuentros de la comunidad."><ActionLink to="/mis-novedades/nueva" label="Publicar" icon="mas" /></PageHeading>
    <form class="search-bar" role="search" @submit.prevent="search"><div class="search-grid search-grid--two">
      <TextField v-model="form.q" type="search" label="Buscar" maxlength="200" /><SelectField v-model="form.kind" label="Tipo" placeholder="Todo" :options="[{ value: 'news', label: 'Novedades' }, { value: 'event', label: 'Eventos' }]" />
    </div><div class="search-actions search-actions--end"><BaseButton type="submit" label="Buscar publicaciones" icon="buscar" /></div></form>
    <AsyncState :loading="loading" :problem="problem" :has-data="!!data" :empty="!items.length" empty-title="No hay publicaciones con esos criterios." empty-message="Prueba otra búsqueda o comparte lo que estás haciendo." @retry="reload">
      <ol class="editorial-list"><li v-for="(item, index) in items" :key="item.id">
        <span class="list-number" aria-hidden="true">{{ newsIndex(index, page) }}</span>
        <div><p class="eyebrow">{{ item.kind === 'event' ? 'EVENTO' : 'NOVEDAD' }}</p><h2 class="item-title"><RouterLink :to="`/novedades/${item.id}`">{{ item.title }}</RouterLink></h2>
          <p v-if="item.event" class="item-needs">{{ eventWhen(item.event) }} · {{ find(eventModes, item.event.mode) }}</p><p>{{ summary(item.body) }}</p>
          <div class="badge-row"><StatusBadge v-if="item.is_highlighted" label="Destacada" tone="warning" /><span class="muted">{{ ownerLabel(item.owner) }} · {{ day(item.published_at) }}</span></div></div>
        <RouterLink :to="`/novedades/${item.id}`" :aria-label="`Abrir ${item.title}`"><BrandIcon name="flecha" /></RouterLink>
      </li></ol><PagerNav v-model:page="page" :pages="pages" />
    </AsyncState>
  </div>
</template>
