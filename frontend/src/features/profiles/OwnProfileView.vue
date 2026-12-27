<script setup lang="ts">
import { reactive, ref, watch } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import SelectField from '../../components/SelectField.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import TextAreaField from '../../components/TextAreaField.vue';
import TextField from '../../components/TextField.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import CatalogPicker from '../shared/CatalogPicker.vue';
import ContactsEditor from '../shared/ContactsEditor.vue';
import type { ContactDraft } from '../shared/ContactsEditor.vue';
import PageHeading from '../shared/PageHeading.vue';
import SpaceLayout from '../space/SpaceLayout.vue';
import { business } from '../../api/business.ts';
import { ownProfile } from '../../api/contracts.ts';
import type { OwnProfile } from '../../api/contracts.ts';
import { ApiClientError } from '../../api/errors.ts';
import { optional, useAction, useLoad } from '../shared/loading.ts';
interface EducationDraft { discipline: { id: string; name: string } | null; institution: { id: string; name: string } | null; condition: string }
const blank = () => ({ full_name: '', bio: '', experience_summary: '', experience_years: '', interests: '', educations: [{ discipline: null, institution: null, condition: '' }] as EducationDraft[], contacts: [{ kind: 'email', value: '', label: '', is_visible: true }] as ContactDraft[], merits: [] as { title: string; description: string; awarded_on: string }[] });
const form = reactive(blank());
const version = ref<string | null>(null);
const revision = ref(0);
const { data, problem, loading, reload } = useLoad(async signal => {
  // Un 404 significa que el perfil todavía no existe: se ofrece crearlo.
  try { return { profile: await business.get('me/profile/', ownProfile, { signal }) as OwnProfile | null }; }
  catch (error) { if (error instanceof ApiClientError && error.problem?.code === 'NOT_FOUND') return { profile: null }; throw error; }
});
function fill(profile: OwnProfile | null) {
  Object.assign(form, blank()); version.value = profile?.updated_at ?? null; revision.value++;
  if (!profile) return;
  Object.assign(form, {
    full_name: profile.full_name, bio: profile.bio ?? '', experience_summary: profile.experience_summary ?? '', experience_years: profile.experience_years?.replace('.', ',') ?? '', interests: profile.interests ?? '',
    educations: profile.educations.map(item => ({ discipline: item.discipline, institution: item.institution, condition: item.condition })),
    contacts: profile.contacts.map(item => ({ kind: item.kind, value: item.value, label: item.label ?? '', is_visible: item.is_visible })),
    merits: profile.merits.map(item => ({ title: item.title, description: item.description ?? '', awarded_on: item.awarded_on ?? '' })),
  });
}
watch(data, value => { if (value) fill(value.profile); });
const { busy, notice, errors, run } = useAction();
async function save() {
  const incomplete: Record<string, string> = {};
  form.educations.forEach((item, index) => {
    if (!item.discipline) incomplete[`educations[${index}].discipline_id`] = 'Elige o añade una disciplina.';
    if (!item.institution) incomplete[`educations[${index}].institution_id`] = 'Elige o añade una institución.';
    if (!item.condition) incomplete[`educations[${index}].condition`] = 'Indica tu condición.';
  });
  const years = form.experience_years.trim().replace(',', '.');
  if (years && !/^(0|[1-9]\d{0,3})(\.\d)?$/.test(years)) incomplete.experience_years = 'Usa un número, por ejemplo 2 o 2,5.';
  if (Object.keys(incomplete).length) { errors.value = incomplete; notice.value = { title: 'Revisa los datos', message: 'Faltan algunos campos obligatorios.', tone: 'danger' }; return; }
  const saved = await run(() => business.put('me/profile/', ownProfile, {
    full_name: form.full_name.trim(), bio: optional(form.bio), experience_summary: optional(form.experience_summary),
    experience_years: years ? (years.includes('.') ? years : years + '.0') : null, interests: optional(form.interests), expected_updated_at: version.value,
    educations: form.educations.map(item => ({ discipline_id: item.discipline!.id, institution_id: item.institution!.id, condition: item.condition })),
    contacts: form.contacts.map(item => ({ kind: item.kind, value: item.value.trim(), label: optional(item.label), is_visible: item.is_visible })),
    merits: form.merits.map(item => ({ title: item.title.trim(), description: optional(item.description), awarded_on: item.awarded_on || null })),
  }), { title: 'Perfil guardado', message: 'Tu perfil está completo y puede aparecer en la bolsa.' });
  if (saved) { data.value = { profile: saved }; fill(saved); }
}
</script>

<template>
  <SpaceLayout>
    <PageHeading eyebrow="MI PERFIL" title="Cuenta qué puedes aportar." lead="Con tu nombre, una formación y un contacto visible, tu perfil aparece en la bolsa." />
    <AsyncState :loading="loading" :problem="problem" :has-data="!!data" @retry="reload">
      <div v-if="data?.profile" class="badge-row"><StatusBadge v-if="data.profile.personal_verified" label="Persona verificada" tone="info" icon="verificado" /><StatusBadge v-else label="Sin verificar" /><StatusBadge v-for="item in data.profile.researcher_badges" :key="item.id" :label="`Investigación · ${item.scope_name}`" tone="success" icon="investigacion" /></div>
      <form :key="revision" class="long-form" novalidate @submit.prevent="save">
        <ActionNotice :notice="notice" />
        <BaseButton v-if="notice?.title === 'Hay una versión más reciente'" label="Cargar la versión actual" variant="secondary" size="small" @click="reload" />
        <section><h2>Sobre ti</h2>
          <TextField v-model="form.full_name" label="Nombre y apellidos" :error="errors.full_name" required maxlength="200" autocomplete="name" />
          <TextAreaField v-model="form.bio" label="Presentación" hint="Qué haces y qué te interesa construir." :error="errors.bio" maxlength="5000" />
          <TextAreaField v-model="form.interests" label="Intereses" hint="Temas, tecnologías o problemas. También se usan al buscar." :error="errors.interests" maxlength="5000" />
        </section>
        <section><h2>Formación</h2><p class="muted">La declaras tú. No equivale a una verificación.</p>
          <fieldset v-for="(item, index) in form.educations" :key="index" class="row-card">
            <legend>Formación {{ index + 1 }}</legend>
            <div class="field-grid">
              <CatalogPicker v-model="item.discipline" kind="disciplines" label="Carrera o disciplina" required :error="errors[`educations[${index}].discipline_id`]" />
              <CatalogPicker v-model="item.institution" kind="institutions" label="Institución" required :error="errors[`educations[${index}].institution_id`]" />
              <SelectField v-model="item.condition" label="Condición" required :error="errors[`educations[${index}].condition`]" :options="[{ value: 'student', label: 'Estudiante' }, { value: 'graduate', label: 'Graduado o graduada' }]" />
            </div>
            <BaseButton v-if="form.educations.length > 1" :label="`Quitar formación ${index + 1}`" variant="text" size="small" @click="form.educations.splice(index, 1); revision++" />
          </fieldset>
          <p v-if="errors.educations" class="ep-field-error" role="alert">{{ errors.educations }}</p>
          <BaseButton v-if="form.educations.length < 50" label="Añadir otra formación" variant="secondary" size="small" icon="mas" @click="form.educations.push({ discipline: null, institution: null, condition: '' })" />
        </section>
        <section><h2>Contacto</h2><p class="muted">Deja visible al menos uno. Los demás solo los ves tú.</p><ContactsEditor v-model="form.contacts" :errors="errors" path="contacts" visibility /></section>
        <section><h2>Experiencia y méritos</h2>
          <TextField v-model="form.experience_years" label="Años de experiencia" :error="errors.experience_years" inputmode="decimal" maxlength="6" />
          <TextAreaField v-model="form.experience_summary" label="Resumen de experiencia" :error="errors.experience_summary" maxlength="5000" />
          <fieldset v-for="(item, index) in form.merits" :key="index" class="row-card"><legend>Mérito {{ index + 1 }}</legend>
            <TextField v-model="item.title" label="Título" required maxlength="200" :error="errors[`merits[${index}].title`]" />
            <TextAreaField v-model="item.description" label="Descripción" :rows="2" maxlength="5000" :error="errors[`merits[${index}].description`]" />
            <TextField v-model="item.awarded_on" label="Fecha" hint="Opcional. Año-mes-día, por ejemplo 2025-06-30." maxlength="10" :error="errors[`merits[${index}].awarded_on`]" />
            <BaseButton :label="`Quitar mérito ${index + 1}`" variant="text" size="small" @click="form.merits.splice(index, 1)" />
          </fieldset>
          <BaseButton v-if="form.merits.length < 100" label="Añadir un mérito" variant="secondary" size="small" icon="mas" @click="form.merits.push({ title: '', description: '', awarded_on: '' })" />
        </section>
        <div class="form-actions"><BaseButton type="submit" label="Guardar mi perfil" :loading="busy" loading-label="Guardando…" /></div>
      </form>
    </AsyncState>
  </SpaceLayout>
</template>
