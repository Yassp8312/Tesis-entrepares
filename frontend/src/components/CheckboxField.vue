<script setup lang="ts">
import { useId } from 'vue';
defineProps<{ modelValue: boolean; label: string; hint?: string; disabled?: boolean }>();
defineEmits<{ 'update:modelValue': [value: boolean] }>();
const id = useId();
</script>

<template>
  <div class="ep-check">
    <input :id="id" type="checkbox" :checked="modelValue" :disabled="disabled" :aria-describedby="hint ? `${id}-hint` : undefined"
      @change="$emit('update:modelValue', ($event.target as HTMLInputElement).checked)" />
    <label :for="id">{{ label }}</label>
    <p v-if="hint" :id="`${id}-hint`" class="ep-field-hint">{{ hint }}</p>
  </div>
</template>
