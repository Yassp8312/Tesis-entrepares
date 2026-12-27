<script setup lang="ts">
import { nextTick, ref, watch } from 'vue';
import InlineNotice from '../../components/InlineNotice.vue';
import type { Notice } from './problems.ts';
const props = defineProps<{ notice: Notice | null }>();
const box = ref<HTMLElement | null>(null);
// El resultado recibe el foco para que también lo perciba quien usa teclado o lector.
watch(() => props.notice, async value => { if (value) { await nextTick(); box.value?.focus(); box.value?.scrollIntoView?.({ block: 'nearest' }); } });
</script>

<template>
  <div v-if="notice" ref="box" tabindex="-1" class="action-notice"><InlineNotice :title="notice.title" :message="notice.message" :tone="notice.tone" :announce="notice.tone === 'danger' ? 'assertive' : 'polite'" /></div>
</template>
