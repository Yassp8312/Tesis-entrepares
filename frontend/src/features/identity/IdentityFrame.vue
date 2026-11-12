<script setup lang="ts">
import { RouterLink } from 'vue-router';
import BrandIcon from '../../components/BrandIcon.vue';
import symbol from '../../assets/brand/symbol.svg';
withDefaults(defineProps<{ number: string; total?: string | null }>(), { total: '06' });
</script>

<template>
  <div class="container identity-page">
    <RouterLink class="text-link identity-back" to="/"><BrandIcon name="flecha" /> Volver al inicio</RouterLink>
    <div class="identity-layout">
      <aside class="identity-story" aria-labelledby="identity-story-title">
        <p class="eyebrow">HACER ALGO JUNTOS EMPIEZA AQUÍ</p>
        <h2 id="identity-story-title">Tu próxima idea <br />puede empezar <br /><em>con alguien más.</em></h2>
        <img :src="symbol" width="156" height="156" alt="" class="identity-symbol" />
        <p class="identity-story-note">Entre disciplinas, entre universidades.<br />Entre personas que tienen algo que aportar.</p>
        <div class="identity-story-bottom"><span>Un punto de encuentro.<br />Muchas formas de colaborar.</span><span class="identity-page-number" aria-hidden="true">{{ number }}<template v-if="total"> / {{ total }}</template></span></div>
      </aside>
      <section class="identity-panel" aria-labelledby="identity-title"><slot /></section>
    </div>
  </div>
</template>

<style src="./identity.css"></style>
