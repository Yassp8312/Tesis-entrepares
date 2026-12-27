<script setup lang="ts">
import BaseButton from '../../components/BaseButton.vue';
defineProps<{ page: number; pages: number; label?: string }>();
defineEmits<{ 'update:page': [value: number] }>();
</script>

<template>
  <nav v-if="pages > 1" class="pager" :aria-label="label ?? 'Páginas de resultados'">
    <BaseButton label="Anterior" variant="secondary" size="small" :disabled="page <= 1" @click="$emit('update:page', page - 1)" />
    <span aria-live="polite">Página {{ page }} de {{ pages }}</span>
    <BaseButton label="Siguiente" variant="secondary" size="small" :disabled="page >= pages" @click="$emit('update:page', page + 1)" />
  </nav>
</template>
