<script setup lang="ts">
import { RouterLink } from 'vue-router';
import StatusBadge from '../../components/StatusBadge.vue';
import AsyncState from '../shared/AsyncState.vue';
import ContactLinks from '../shared/ContactLinks.vue';
import ContentActions from '../shared/ContentActions.vue';
import { business } from '../../api/business.ts';
import { opportunityPublic } from '../../api/contracts.ts';
import { amount, coverages, day, find, lastDay, newsIndex, payments } from '../shared/labels.ts';
import { useLoad } from '../shared/loading.ts';
const props = defineProps<{ id: string }>();
const { data, problem, loading, reload } = useLoad(signal => business.get(`opportunities/${props.id}/`, opportunityPublic, { signal }), [() => props.id]);
</script>

<template>
  <div class="container page">
    <RouterLink class="text-link" to="/oportunidades">← Volver a oportunidades</RouterLink>
    <AsyncState :loading="loading" :problem="problem" :has-data="!!data" @retry="reload">
      <article v-if="data" class="detail-layout">
        <div class="detail-main">
          <p class="eyebrow">{{ data.area }}</p><h1>{{ data.title }}</h1><p class="lead preserve">{{ data.description }}</p>
          <div class="badge-row"><StatusBadge label="Abierta a colaboración" tone="success" /><StatusBadge v-if="data.is_highlighted" label="Destacada" tone="warning" />
            <RouterLink v-if="data.owner.kind === 'organization'" :to="`/organizaciones/${data.owner.organization_id}`">{{ data.owner.name }}</RouterLink><span v-else class="muted">Publicación personal</span></div>
          <section><h2>Qué necesita el proyecto</h2><ol class="needs-list"><li v-for="(need, index) in data.needs" :key="index"><span class="list-number" aria-hidden="true">{{ newsIndex(index) }}</span><p class="preserve">{{ need.description }}</p></li></ol></section>
          <p class="fine-print">Publicada el {{ day(data.published_at) }} · Abierta hasta el {{ lastDay(data.expires_at) }}</p>
          <ContentActions kind="opportunity" :id="data.id" :highlighted="data.is_highlighted" @changed="reload" />
        </div>
        <aside class="detail-aside"><p class="eyebrow">INFORMACIÓN PARA DECIDIR</p>
          <template v-if="data.funding"><p>Financiación estimada</p><p class="big-number">{{ amount(data.funding) }}</p><p>{{ find(coverages, data.funding.coverage) }} · {{ find(payments, data.funding.payment_kind) }}</p><p v-if="data.funding.payment_detail" class="preserve">{{ data.funding.payment_detail }}</p><p class="fine-print">Monto declarado por quien publica. Entrepares no gestiona pagos.</p></template>
          <p v-else>Sin financiación declarada.</p><hr />
          <p>Responsable de contacto</p><p class="aside-name">{{ data.responsible_label }}</p><ContactLinks :contacts="data.public_contacts" /><p class="fine-print">Este contacto es público. La conversación continúa fuera de Entrepares.</p>
        </aside>
      </article>
    </AsyncState>
  </div>
</template>
