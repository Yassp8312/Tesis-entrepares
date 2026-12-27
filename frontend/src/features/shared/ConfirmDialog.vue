<script setup lang="ts">
import { ref, watch } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import ModalDialog from '../../components/ModalDialog.vue';
import TextAreaField from '../../components/TextAreaField.vue';
import ActionNotice from './ActionNotice.vue';
import type { Notice } from './problems.ts';
const props = withDefaults(defineProps<{ modelValue: boolean; title: string; description?: string; action: string; danger?: boolean; busy?: boolean; reason?: string; reasonHint?: string; reasonError?: string; notice?: Notice | null }>(), { danger: false, notice: null });
const emit = defineEmits<{ 'update:modelValue': [value: boolean]; confirm: [reason: string] }>();
const text = ref('');
const missing = ref('');
watch(() => props.modelValue, open => { if (open) { text.value = ''; missing.value = ''; } });
function confirm() {
  if (props.reason && !text.value.trim()) { missing.value = 'Escribe una explicación breve.'; return; }
  missing.value = ''; emit('confirm', text.value.trim());
}
</script>

<template>
  <ModalDialog :model-value="modelValue" :title="title" :description="description" @update:model-value="$emit('update:modelValue', $event)">
    <div class="stack">
      <ActionNotice :notice="notice" />
      <slot />
      <TextAreaField v-if="reason" v-model="text" :label="reason" :hint="reasonHint" :error="missing || reasonError" required maxlength="5000" />
    </div>
    <template #footer>
      <BaseButton label="Cancelar" variant="secondary" :disabled="busy" @click="$emit('update:modelValue', false)" />
      <BaseButton :label="action" :variant="danger ? 'danger' : 'primary'" :loading="busy" @click="confirm" />
    </template>
  </ModalDialog>
</template>
