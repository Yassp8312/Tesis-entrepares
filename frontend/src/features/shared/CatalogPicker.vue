<script setup lang="ts">
import { onBeforeUnmount, ref, useId } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import FormField from '../../components/FormField.vue';
import SelectField from '../../components/SelectField.vue';
import { business } from '../../api/business.ts';
import { catalogName, institution } from '../../api/contracts.ts';
import type { CatalogName } from '../../api/contracts.ts';
import { institutionKinds } from './labels.ts';
import { useAction } from './loading.ts';
const props = defineProps<{ modelValue: { id: string; name: string } | null; kind: 'disciplines' | 'institutions'; label: string; hint?: string; error?: string; required?: boolean }>();
const emit = defineEmits<{ 'update:modelValue': [value: { id: string; name: string } | null] }>();
const listId = useId();
const text = ref(props.modelValue?.name ?? '');
const options = ref<CatalogName[]>([]);
const searched = ref(false);
const active = ref(-1);
const kind = ref('university');
const action = useAction();
let timer: ReturnType<typeof setTimeout> | undefined;
let controller: AbortController | null = null;
const shape = () => props.kind === 'disciplines' ? catalogName : institution;
function search(value: string) {
  text.value = value; active.value = -1;
  if (props.modelValue && value !== props.modelValue.name) emit('update:modelValue', null);
  clearTimeout(timer); controller?.abort(); searched.value = false; options.value = [];
  if (value.trim().length < 2) return;
  timer = setTimeout(async () => {
    const current = controller = new AbortController();
    try {
      const result = await business.list(`catalog/${props.kind}/`, shape(), { query: { q: value.trim(), page_size: 8 }, signal: current.signal });
      if (current === controller) { options.value = result.results; searched.value = true; }
    } catch { /* La búsqueda es una ayuda; el servidor valida la entrada elegida. */ }
  }, 250);
}
function choose(option: { id: string; name: string }) { text.value = option.name; options.value = []; searched.value = false; emit('update:modelValue', { id: option.id, name: option.name }); }
async function declare() {
  const name = text.value.trim();
  const body: Record<string, string> = props.kind === 'disciplines' ? { name } : { name, kind: kind.value };
  const created = await action.run(() => business.create(`catalog/${props.kind}/`, shape(), body));
  if (created) choose(created);
}
function key(event: KeyboardEvent) {
  if (!options.value.length) return;
  if (event.key === 'ArrowDown') { event.preventDefault(); active.value = (active.value + 1) % options.value.length; }
  else if (event.key === 'ArrowUp') { event.preventDefault(); active.value = (active.value - 1 + options.value.length) % options.value.length; }
  else if (event.key === 'Enter' && active.value >= 0) { event.preventDefault(); choose(options.value[active.value]); }
  else if (event.key === 'Escape') { options.value = []; searched.value = false; }
}
onBeforeUnmount(() => { clearTimeout(timer); controller?.abort(); });
</script>

<template>
  <div class="picker">
    <FormField :label="label" :hint="hint" :error="error ?? action.errors.value.name" :required="required" v-slot="{ inputId, describedBy, invalid }">
      <input :id="inputId" class="ep-control" type="text" role="combobox" autocomplete="off" maxlength="200" :value="text" :aria-invalid="invalid" :aria-describedby="describedBy"
        aria-autocomplete="list" :aria-controls="listId" :aria-expanded="options.length > 0" :aria-activedescendant="active >= 0 ? `${listId}-${active}` : undefined"
        @input="search(($event.target as HTMLInputElement).value)" @keydown="key" />
    </FormField>
    <ul v-show="options.length" :id="listId" class="picker-options" role="listbox" :aria-label="label">
      <li v-for="(option, index) in options" :id="`${listId}-${index}`" :key="option.id" role="option" :aria-selected="index === active" :class="{ 'is-active': index === active }" @mousedown.prevent="choose(option)">
        {{ option.name }}<small v-if="option.origin === 'declared'">Añadida por la comunidad</small>
      </li>
    </ul>
    <p v-if="modelValue" class="picker-chosen" role="status">Seleccionaste: {{ modelValue.name }}</p>
    <div v-else-if="searched" class="picker-declare">
      <p>¿No aparece? Puedes añadirla.</p>
      <SelectField v-if="props.kind === 'institutions'" v-model="kind" label="Tipo de institución" :options="institutionKinds" required />
      <BaseButton :label="`Añadir «${text.trim()}»`" variant="secondary" size="small" :loading="action.busy.value" @click="declare" />
    </div>
  </div>
</template>
