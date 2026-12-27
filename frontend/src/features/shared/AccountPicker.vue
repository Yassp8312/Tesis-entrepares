<script setup lang="ts">
import { ref } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import TextField from '../../components/TextField.vue';
import { business } from '../../api/business.ts';
import { profileSummary } from '../../api/contracts.ts';
import type { ProfileSummary } from '../../api/contracts.ts';
import { isUuid } from '../../api/errors.ts';
defineProps<{ modelValue: string; label: string; error?: string; organizationId?: string }>();
const emit = defineEmits<{ 'update:modelValue': [value: string] }>();
const text = ref(''); const results = ref<ProfileSummary[]>([]); const busy = ref(false); const message = ref(''); const chosen = ref('');
async function search(organizationId?: string) {
  const q = text.value.trim(); message.value = ''; results.value = []; chosen.value = '';
  if (isUuid(q)) { chosen.value = 'Cuenta indicada por su identificador'; emit('update:modelValue', q); return; }
  if (!q) { message.value = 'Escribe un nombre o un identificador.'; return; }
  busy.value = true; emit('update:modelValue', '');
  try { const found = await business.list('directory/profiles/', profileSummary, { query: { q, page_size: 8 }, organizationId }); results.value = found.results; if (!found.count) message.value = 'No encontramos perfiles con ese nombre.'; }
  catch { message.value = 'No puedes buscar por nombre en este momento. Pide a la persona el identificador que aparece en «Mi cuenta».'; }
  finally { busy.value = false; }
}
function choose(person: ProfileSummary) { chosen.value = person.full_name; results.value = []; emit('update:modelValue', person.account_id); }
</script>

<template>
  <div class="stack stack--tight">
    <div class="inline-search"><TextField v-model="text" :label="label" hint="Busca por nombre o pega el identificador de la cuenta." required maxlength="200" :error="error" @keydown.enter.prevent="search(organizationId)" /><BaseButton label="Buscar" variant="secondary" :loading="busy" @click="search(organizationId)" /></div>
    <ul v-if="results.length" class="choice-list"><li v-for="person in results" :key="person.id"><button type="button" @click="choose(person)"><strong>{{ person.full_name }}</strong><small>{{ person.educations[0]?.discipline.name }} · {{ person.educations[0]?.institution.name }}</small></button></li></ul>
    <p v-if="modelValue" class="picker-chosen" role="status">Seleccionaste: {{ chosen }}</p><p v-else-if="message" class="muted" role="status">{{ message }}</p>
  </div>
</template>
