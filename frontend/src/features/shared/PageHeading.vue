<script setup lang="ts">
defineProps<{ eyebrow: string; title: string; lead?: string }>();
</script>

<template>
  <header class="page-heading">
    <div><p class="eyebrow">{{ eyebrow }}</p><h1>{{ title }}</h1><p v-if="lead" class="lead">{{ lead }}</p></div>
    <div v-if="$slots.default" class="page-heading-aside"><slot /></div>
  </header>
</template>
