<script setup lang="ts">
import BaseButton from '../../components/BaseButton.vue';
import InlineNotice from '../../components/InlineNotice.vue';
import type { Notice } from './problems.ts';
withDefaults(defineProps<{ loading: boolean; problem: Notice | null; empty?: boolean; emptyTitle?: string; emptyMessage?: string; hasData: boolean }>(), { emptyTitle: 'Todavía no hay nada aquí', emptyMessage: '' });
defineEmits<{ retry: [] }>();
</script>

<template>
  <p v-if="loading && !hasData" class="async-loading" role="status"><span class="ep-spinner" aria-hidden="true"></span> Cargando…</p>
  <div v-else-if="problem" class="async-problem">
    <InlineNotice :title="problem.title" :message="problem.message" tone="danger" announce="assertive" />
    <BaseButton label="Volver a intentar" variant="secondary" size="small" @click="$emit('retry')" />
  </div>
  <div v-else-if="empty" class="async-empty" role="status"><h2>{{ emptyTitle }}</h2><p v-if="emptyMessage">{{ emptyMessage }}</p><slot name="empty" /></div>
  <div v-else-if="hasData" :aria-busy="loading ? 'true' : undefined"><slot /></div>
</template>
