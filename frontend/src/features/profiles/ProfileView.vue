<script setup lang="ts">
import { RouterLink } from 'vue-router';
import StatusBadge from '../../components/StatusBadge.vue';
import AsyncState from '../shared/AsyncState.vue';
import ContactLinks from '../shared/ContactLinks.vue';
import RequireSession from '../shared/RequireSession.vue';
import { business } from '../../api/business.ts';
import { profileDetail } from '../../api/contracts.ts';
import { conditions, day, initials } from '../shared/labels.ts';
import { useLoad } from '../shared/loading.ts';
import { useIdentity } from '../identity/context.ts';
import { directoryContext } from './context.ts';
const props = defineProps<{ id: string }>();
const { session } = useIdentity();
const context = directoryContext(session);
const { data, problem, loading, reload } = useLoad(signal => business.get(`directory/profiles/${props.id}/`, profileDetail, { organizationId: context.value || undefined, signal }), [() => props.id]);
</script>

<template>
  <RequireSession>
    <div class="container page">
      <RouterLink class="text-link" to="/perfiles">← Volver a perfiles</RouterLink>
      <AsyncState :loading="loading" :problem="problem" :has-data="!!data" @retry="reload">
        <article v-if="data" class="detail-layout">
          <div class="detail-main">
            <div class="profile-title"><span class="avatar avatar--large" aria-hidden="true">{{ initials(data.full_name) }}</span><div><h1>{{ data.full_name }}</h1>
              <div class="badge-row"><StatusBadge v-if="data.personal_verified" label="Persona verificada" tone="info" icon="verificado" /><StatusBadge v-else label="Sin verificar" /><StatusBadge v-for="item in data.researcher_badges" :key="item.id" :label="`Investigación · ${item.scope_name}`" tone="success" icon="investigacion" /></div></div></div>
            <p v-if="data.bio" class="lead preserve">{{ data.bio }}</p>
            <section><h2>Formación declarada</h2><ul class="plain-list"><li v-for="item in data.educations" :key="item.id"><strong>{{ item.discipline.name }}</strong><span>{{ conditions[item.condition] }} · {{ item.institution.name }}</span></li></ul></section>
            <section v-if="data.experience_summary || data.experience_years"><h2>Experiencia</h2><p v-if="data.experience_years" class="muted">{{ data.experience_years.replace('.0', '').replace('.', ',') }} años de experiencia declarados</p><p class="preserve">{{ data.experience_summary }}</p></section>
            <section v-if="data.interests"><h2>Intereses</h2><p class="preserve">{{ data.interests }}</p></section>
            <section v-if="data.merits.length"><h2>Méritos declarados</h2><ul class="plain-list"><li v-for="(item, index) in data.merits" :key="index"><strong>{{ item.title }}</strong><span v-if="item.awarded_on">{{ day(item.awarded_on) }}</span><p v-if="item.description" class="preserve">{{ item.description }}</p></li></ul></section>
          </div>
          <aside class="detail-aside" aria-labelledby="contact-title">
            <h2 id="contact-title">Contacto</h2><ContactLinks :contacts="data.contacts" />
            <p class="fine-print">La conversación continúa fuera de Entrepares.</p>
            <p class="fine-print">La verificación respalda a la persona. La formación, la experiencia y los méritos los declara ella.</p>
            <details class="technical"><summary>Identificador de cuenta</summary><code>{{ data.account_id }}</code></details>
          </aside>
        </article>
      </AsyncState>
    </div>
  </RequireSession>
</template>
