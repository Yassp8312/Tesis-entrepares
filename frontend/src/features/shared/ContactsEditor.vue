<script setup lang="ts">
import BaseButton from '../../components/BaseButton.vue';
import CheckboxField from '../../components/CheckboxField.vue';
import SelectField from '../../components/SelectField.vue';
import TextField from '../../components/TextField.vue';
import type { ContactKind } from '../../api/contracts.ts';
import { contactKinds } from './labels.ts';
import type { FieldErrors } from './problems.ts';
export interface ContactDraft { kind: ContactKind; value: string; label: string; is_visible: boolean }
const props = defineProps<{ modelValue: ContactDraft[]; errors: FieldErrors; path: string; visibility?: boolean }>();
const emit = defineEmits<{ 'update:modelValue': [value: ContactDraft[]] }>();
const hints: Record<ContactKind, string> = { email: 'nombre@ejemplo.cu', phone: 'Con prefijo si no es de Cuba.', whatsapp: 'Con prefijo si no es de Cuba.', telegram: '@usuario' };
function change(index: number, patch: Partial<ContactDraft>) { emit('update:modelValue', props.modelValue.map((item, i) => i === index ? { ...item, ...patch } : item)); }
function add() { emit('update:modelValue', [...props.modelValue, { kind: 'email', value: '', label: '', is_visible: true }]); }
function remove(index: number) { emit('update:modelValue', props.modelValue.filter((_, i) => i !== index)); }
</script>

<template>
  <div class="stack">
    <fieldset v-for="(contact, index) in modelValue" :key="index" class="row-card">
      <legend>Contacto {{ index + 1 }}</legend>
      <div class="field-grid">
        <SelectField label="Medio" :model-value="contact.kind" :options="contactKinds" required @update:model-value="change(index, { kind: $event as ContactKind })" />
        <TextField label="Dato de contacto" :model-value="contact.value" :hint="hints[contact.kind]" :error="errors[`${path}[${index}].value`]" required maxlength="320" @update:model-value="change(index, { value: $event })" />
        <TextField label="Nombre para mostrar" :model-value="contact.label" hint="Opcional. Por ejemplo, «Coordinación»." maxlength="80" :error="errors[`${path}[${index}].label`]" @update:model-value="change(index, { label: $event })" />
      </div>
      <CheckboxField v-if="visibility" label="Mostrar en mi perfil" :model-value="contact.is_visible" hint="Solo lo ven personas verificadas y organizaciones autorizadas." @update:model-value="change(index, { is_visible: $event })" />
      <BaseButton v-if="modelValue.length > 1" :label="`Quitar contacto ${index + 1}`" variant="text" size="small" @click="remove(index)" />
    </fieldset>
    <p v-if="errors[path]" class="ep-field-error" role="alert">{{ errors[path] }}</p>
    <BaseButton v-if="modelValue.length < 50" label="Añadir otro contacto" variant="secondary" size="small" icon="mas" @click="add" />
  </div>
</template>
