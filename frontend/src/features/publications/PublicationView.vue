<script setup lang="ts">
import { RouterLink } from 'vue-router';
import StatusBadge from '../../components/StatusBadge.vue';
import AsyncState from '../shared/AsyncState.vue';
import ContentActions from '../shared/ContentActions.vue';
import { business } from '../../api/business.ts';
import { publicationPublic } from '../../api/contracts.ts';
import { contactLabel, day, eventModes, eventWhen, find } from '../shared/labels.ts';
import { useLoad } from '../shared/loading.ts';
const props = defineProps<{ id: string }>();
const { data, problem, loading, reload } = useLoad(signal => business.get(`publications/${props.id}/`, publicationPublic, { signal }), [() => props.id]);
</script>

<template>
  <div class="container page">
    <RouterLink class="text-link" to="/novedades">← Volver a novedades</RouterLink>
    <AsyncState :loading="loading" :problem="problem" :has-data="!!data" @retry="reload">
      <article v-if="data" :class="data.event ? 'detail-layout' : 'reading'">
        <div class="detail-main">
          <p class="eyebrow">{{ data.kind === 'event' ? 'EVENTO' : 'NOVEDAD' }}</p><h1>{{ data.title }}</h1>
          <div class="badge-row"><StatusBadge v-if="data.is_highlighted" label="Destacada" tone="warning" /><RouterLink v-if="data.owner.kind === 'organization'" :to="`/organizaciones/${data.owner.organization_id}`">{{ data.owner.name }}</RouterLink><span v-else class="muted">Publicación personal</span><span class="muted">{{ day(data.published_at) }}</span></div>
          <p class="preserve body-text">{{ data.body }}</p>
          <ContentActions kind="publication" :id="data.id" :highlighted="data.is_highlighted" @changed="reload" />
        </div>
        <aside v-if="data.event" class="detail-aside"><p class="eyebrow">CUÁNDO Y DÓNDE</p>
          <p class="aside-name">{{ eventWhen(data.event) }}</p><p v-if="data.event.start_time" class="fine-print">Hora de {{ data.event.time_zone === 'America/Havana' ? 'Cuba' : data.event.time_zone }}</p>
          <p>{{ find(eventModes, data.event.mode) }}</p><p v-if="data.event.venue" class="preserve">{{ data.event.venue }}</p>
          <a v-if="data.event.participation_url" class="ep-button ep-button--primary" :href="data.event.participation_url" target="_blank" rel="noopener noreferrer">Abrir enlace del evento</a>
          <p v-if="data.event.contact">{{ data.event.contact.label ?? contactLabel(data.event.contact.kind) }}: <strong>{{ data.event.contact.value }}</strong></p>
          <p class="fine-print">La participación se coordina fuera de Entrepares.</p>
        </aside>
      </article>
    </AsyncState>
  </div>
</template>
