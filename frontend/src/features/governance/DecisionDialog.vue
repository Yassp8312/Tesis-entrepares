<script setup lang="ts">
import { ref, watch } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import ModalDialog from '../../components/ModalDialog.vue';
import SelectField from '../../components/SelectField.vue';
import TextAreaField from '../../components/TextAreaField.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import type { FieldErrors, Notice } from '../shared/problems.ts';
const props = defineProps<{ modelValue: boolean; title: string; description?: string; busy: boolean; notice: Notice | null; errors: FieldErrors; evidence?: boolean; options?: { value: string; label: string }[] }>();
const emit = defineEmits<{ 'update:modelValue': [value: boolean]; decide: [value: { decision: string; reason: string; evidence: string }] }>();
const decision = ref(''); const reason = ref(''); const evidence = ref(''); const local = ref<FieldErrors>({});
const choices = () => props.options ?? [{ value: 'approved', label: 'Aprobar' }, { value: 'rejected', label: 'No aprobar' }];
watch(() => props.modelValue, open => { if (open) { decision.value = ''; reason.value = ''; evidence.value = ''; local.value = {}; } });
function decide() {
  local.value = {};
  if (!decision.value) local.value.decision = 'Elige una decisión.';
  if (!reason.value.trim()) local.value.reason = 'Escribe el motivo.';
  if (Object.keys(local.value).length) return;
  emit('decide', { decision: decision.value, reason: reason.value.trim(), evidence: evidence.value.trim() });
}
</script>

<template>
  <ModalDialog :model-value="modelValue" :title="title" :description="description" @update:model-value="$emit('update:modelValue', $event)">
    <div class="stack"><ActionNotice :notice="notice" /><slot />
      <SelectField v-model="decision" label="Decisión" :options="choices()" required :error="local.decision ?? errors.decision ?? errors.status" />
      <TextAreaField v-model="reason" label="Motivo" hint="Lo verá la persona afectada." required maxlength="5000" :error="local.reason ?? errors.reason" />
      <TextAreaField v-if="props.evidence" v-model="evidence" label="Respaldo revisado" hint="Qué comprobaste. Es privado; no copies documentos ni números de identidad." :rows="2" maxlength="5000" :error="errors.evidence_reference" />
    </div>
    <template #footer><BaseButton label="Cancelar" variant="secondary" :disabled="busy" @click="$emit('update:modelValue', false)" /><BaseButton label="Registrar decisión" :loading="busy" @click="decide" /></template>
  </ModalDialog>
</template>
