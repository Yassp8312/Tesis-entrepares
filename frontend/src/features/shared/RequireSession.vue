<script setup lang="ts">
import { ref, watch } from 'vue';
import ActionLink from '../../components/ActionLink.vue';
import BaseButton from '../../components/BaseButton.vue';
import { useIdentity } from '../identity/context.ts';
const { session } = useIdentity();
// Una comprobación en segundo plano no desmonta la página: se perdería un formulario a medias.
const owner = ref<string | null>(session.state.account?.id ?? null);
watch(() => [session.state.status, session.state.account?.id] as const, ([status, id]) => {
  if (id) owner.value = id;
  else if (!['checking', 'unknown'].includes(status)) owner.value = null;
}, { immediate: true });
</script>

<template>
  <div v-if="owner" :key="owner"><slot /></div>
  <div v-else-if="['unknown', 'checking'].includes(session.state.status)" class="container async-loading" role="status"><span class="ep-spinner" aria-hidden="true"></span> Comprobando tu cuenta…</div>
  <div v-else class="container async-empty">
    <h1>{{ session.state.status === 'unavailable' ? 'No pudimos comprobar tu sesión' : 'Entra para continuar' }}</h1>
    <p>{{ session.state.status === 'unavailable' ? 'Revisa tu conexión y vuelve a intentarlo.' : 'Esta parte de Entrepares necesita tu cuenta.' }}</p>
    <BaseButton v-if="session.state.status === 'unavailable'" label="Volver a comprobar" @click="session.refresh" />
    <div v-else class="button-row"><ActionLink to="/entrar" label="Entrar" /><ActionLink to="/registro" label="Crear cuenta" variant="secondary" /></div>
  </div>
</template>
