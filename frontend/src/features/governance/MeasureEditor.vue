<script setup lang="ts">
import CheckboxField from '../../components/CheckboxField.vue';
import SelectField from '../../components/SelectField.vue';
import TextAreaField from '../../components/TextAreaField.vue';
import { contexts, restrictable } from '../shared/labels.ts';
import type { MeasureDraft } from './measures.ts';
const model = defineModel<MeasureDraft>({ required: true });
defineProps<{ errors: Record<string, string>; path: string; optional?: boolean }>();
const durations = [{ value: '7', label: '7 días' }, { value: '30', label: '30 días' }, { value: '90', label: '90 días' }, { value: '0', label: 'Sin fecha de fin' }];
function toggle(code: string, on: boolean) { model.value = { ...model.value, codes: on ? [...model.value.codes, code] : model.value.codes.filter(item => item !== code) }; }
const set = (patch: Partial<MeasureDraft>) => { model.value = { ...model.value, ...patch }; };
</script>

<template>
  <fieldset class="row-card"><legend>Medida para quien publicó</legend>
    <SelectField :model-value="model.kind" label="Medida" :placeholder="optional ? 'Ninguna' : 'Selecciona una opción'" :required="!optional" :options="[{ value: 'warning', label: 'Advertencia' }, { value: 'ban', label: 'Bloquear acciones' }]" :error="errors.measure" @update:model-value="set({ kind: $event as MeasureDraft['kind'] })" />
    <template v-if="model.kind"><TextAreaField :model-value="model.note" label="Explicación para la persona" :rows="2" maxlength="5000" :error="errors[`${path}.note`]" @update:model-value="set({ note: $event })" />
      <template v-if="model.kind === 'ban'"><div class="field-grid"><SelectField :model-value="model.days" label="Duración" required :options="durations" :error="errors[`${path}.ends_at`]" @update:model-value="set({ days: $event })" /><SelectField :model-value="model.context" label="Contexto" required :options="contexts" @update:model-value="set({ context: $event })" /></div>
        <fieldset class="check-group"><legend>Acciones que se bloquean</legend><CheckboxField v-for="item in restrictable" :key="item.value" :label="item.label" :model-value="model.codes.includes(item.value)" @update:model-value="toggle(item.value, $event)" /></fieldset><p v-if="errors.codes" class="ep-field-error" role="alert">{{ errors.codes }}</p></template>
      <p class="fine-print">La persona podrá pedir una revisión en cualquier caso.</p></template>
  </fieldset>
</template>
