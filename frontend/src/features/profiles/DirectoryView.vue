<script setup lang="ts">
import { computed, reactive, ref } from 'vue';
import { RouterLink } from 'vue-router';
import ActionLink from '../../components/ActionLink.vue';
import BaseButton from '../../components/BaseButton.vue';
import BrandIcon from '../../components/BrandIcon.vue';
import CheckboxField from '../../components/CheckboxField.vue';
import SelectField from '../../components/SelectField.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import TextField from '../../components/TextField.vue';
import AsyncState from '../shared/AsyncState.vue';
import CatalogPicker from '../shared/CatalogPicker.vue';
import PageHeading from '../shared/PageHeading.vue';
import PagerNav from '../shared/PagerNav.vue';
import RequireSession from '../shared/RequireSession.vue';
import { business } from '../../api/business.ts';
import { profileSummary } from '../../api/contracts.ts';
import { conditions, initials, summary } from '../shared/labels.ts';
import { useList } from '../shared/loading.ts';
import { isCode } from '../shared/problems.ts';
import { useIdentity } from '../identity/context.ts';
import { directoryContext } from './context.ts';
const { session } = useIdentity();
const form = reactive({ q: '', condition: '', researcher: false, discipline: null as { id: string; name: string } | null, institution: null as { id: string; name: string } | null });
const applied = ref<Record<string, string | boolean | undefined>>({});
const context = directoryContext(session);
const { data, items, problem, failure, loading, page, pages, reload } = useList(
  (number, signal) => business.list('directory/profiles/', profileSummary, { query: { ...applied.value, page: number }, organizationId: context.value || undefined, signal }), [applied, context]);
const contextOptions = computed(() => [{ value: '', label: 'A título personal' }, ...(session.state.access?.organization_contexts ?? []).map(row => ({ value: row.organization_id, label: row.name }))]);
const denied = computed(() => isCode(failure.value, 'FORBIDDEN'));
function search() {
  applied.value = { q: form.q.trim() || undefined, condition: form.condition || undefined, discipline_id: form.discipline?.id, institution_id: form.institution?.id, researcher: form.researcher || undefined };
}
</script>

<template>
  <RequireSession>
    <div class="container page">
      <PageHeading eyebrow="BOLSA DE PERFILES" title="Encuentra otra mirada." lead="Busca personas por su disciplina y conoce qué pueden aportar."><span class="page-note"><BrandIcon name="candado" /> Solo con acceso a la bolsa</span></PageHeading>
      <SelectField v-if="contextOptions.length > 1" v-model="context" class="context-field" label="Consultar" :options="contextOptions.slice(1)" placeholder="A título personal" />
      <form class="search-bar" role="search" @submit.prevent="search">
        <div class="search-grid">
          <TextField v-model="form.q" type="search" label="Nombre, disciplina o interés" maxlength="200" />
          <CatalogPicker v-model="form.discipline" kind="disciplines" label="Disciplina" />
          <CatalogPicker v-model="form.institution" kind="institutions" label="Institución" />
          <SelectField v-model="form.condition" label="Condición" placeholder="Cualquiera" :options="[{ value: 'student', label: 'Estudiante' }, { value: 'graduate', label: 'Graduado o graduada' }]" />
        </div>
        <div class="search-actions"><CheckboxField v-model="form.researcher" label="Solo con distinción de investigador" /><BaseButton type="submit" label="Buscar perfiles" icon="buscar" /></div>
      </form>
      <div v-if="denied" class="async-empty">
        <h2>La bolsa se abre con tu verificación.</h2>
        <p>La consultan personas verificadas y representantes de organizaciones verificadas. Mientras tanto, tu perfil completo ya puede aparecer aquí.</p>
        <div class="button-row"><ActionLink to="/mi-verificacion" label="Solicitar verificación" /><ActionLink to="/mi-perfil" label="Completar mi perfil" variant="secondary" /></div>
      </div>
      <AsyncState v-else :loading="loading" :problem="problem" :has-data="!!data" :empty="!items.length" empty-title="No encontramos perfiles con esos filtros." empty-message="Prueba con menos filtros o con otra palabra." @retry="reload">
        <p class="result-count" role="status">{{ data!.count === 1 ? '1 perfil' : `${data!.count} perfiles` }}</p>
        <ul class="people-list">
          <li v-for="person in items" :key="person.id">
            <span class="avatar" aria-hidden="true">{{ initials(person.full_name) }}</span>
            <div class="people-copy">
              <h2><RouterLink :to="`/perfiles/${person.id}`">{{ person.full_name }}</RouterLink></h2>
              <p v-for="item in person.educations.slice(0, 2)" :key="item.id"><strong>{{ conditions[item.condition] }} · {{ item.discipline.name }}</strong><br /><span class="muted">{{ item.institution.name }}</span></p>
              <p v-if="person.bio">{{ summary(person.bio) }}</p>
              <div class="badge-row"><StatusBadge v-if="person.personal_verified" label="Persona verificada" tone="info" icon="verificado" /><StatusBadge v-else label="Sin verificar" /><StatusBadge v-for="item in person.researcher_badges" :key="item.id" :label="`Investigación · ${item.scope_name}`" tone="success" icon="investigacion" /></div>
            </div>
            <ActionLink :to="`/perfiles/${person.id}`" label="Ver perfil" variant="secondary" icon="flecha" :aria-label="`Ver el perfil de ${person.full_name}`" />
          </li>
        </ul>
        <PagerNav v-model:page="page" :pages="pages" />
      </AsyncState>
    </div>
  </RequireSession>
</template>
