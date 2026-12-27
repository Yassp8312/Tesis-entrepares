<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from 'vue';
import { RouterLink } from 'vue-router';
import IdentityFrame from './IdentityFrame.vue';
import BaseButton from '../../components/BaseButton.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import InlineNotice from '../../components/InlineNotice.vue';
import { useIdentity } from './context.ts';
import { identityProblem } from './presentation.ts';
import type { IdentityProblem } from './presentation.ts';

const { session } = useIdentity();
const confirmationBusy = ref(false);
const confirmationSent = ref(false);
const problem = ref<IdentityProblem>();
const summary = ref<HTMLElement>();
watch(() => session.state.privacyEpoch, () => { problem.value = undefined; confirmationSent.value = false; });
onMounted(() => { void session.refresh(); });
async function focusSummary() { await nextTick(); summary.value?.focus(); }
async function confirm() {
  if (confirmationBusy.value || session.state.busy) return;
  confirmationBusy.value = true; confirmationSent.value = false; problem.value = undefined;
  const epoch = session.state.privacyEpoch;
  try { await session.service.requestConfirmation(); if (epoch === session.state.privacyEpoch) confirmationSent.value = true; }
  catch (error) { if (epoch === session.state.privacyEpoch) problem.value = identityProblem('confirm-email', error); }
  finally { confirmationBusy.value = false; await focusSummary(); }
}
async function logout() {
  problem.value = undefined; confirmationSent.value = false;
  try { await session.logout(); }
  catch { /* La vista presenta el resultado incierto del estado central. */ }
  await focusSummary();
}
</script>

<template>
  <IdentityFrame number="TU CUENTA" :total="null">
    <p class="eyebrow identity-kicker">TU ESPACIO EN ENTREPARES</p>
    <h1 id="identity-title">Aquí empieza tu comunidad.</h1>
    <p class="identity-intro">Tu cuenta, tus respaldos y las organizaciones que representas.</p>
    <div v-if="['unknown', 'checking', 'closing'].includes(session.state.status)" class="identity-result" role="status" aria-live="polite">
      <p>{{ session.state.status === 'closing' ? 'Cerrando la sesión…' : 'Comprobando tu cuenta…' }}</p>
    </div>
    <div v-else-if="session.state.status === 'anonymous'" ref="summary" tabindex="-1" class="identity-result" role="status">
      <h2>No hay una sesión iniciada</h2><p>Puedes entrar a tu cuenta para continuar.</p>
      <RouterLink class="ep-button ep-button--primary" to="/entrar">Entrar a Entrepares</RouterLink>
    </div>
    <div v-else-if="session.state.status === 'unavailable'" ref="summary" tabindex="-1" class="identity-result">
      <InlineNotice :title="session.state.logoutUncertain ? 'No pudimos confirmar el cierre' : 'No pudimos comprobar tu sesión'"
        message="No se muestran datos privados guardados. Comprueba la conexión y vuelve a consultar tu sesión o intenta cerrarla." tone="danger" announce="assertive" />
      <BaseButton label="Comprobar sesión" @click="session.refresh" />
      <BaseButton v-if="session.state.logoutUncertain" label="Reintentar cierre de sesión" variant="secondary" :loading="session.state.busy" @click="logout" />
      <RouterLink class="text-link" to="/entrar">Ir a entrar</RouterLink>
    </div>
    <div v-else-if="session.state.account" class="account-details">
      <div class="account-address"><span>Correo de acceso</span><strong>{{ session.state.account.email }}</strong></div>
      <dl class="account-facts">
        <div><dt>Control del correo</dt><dd><StatusBadge :label="session.state.account.email_confirmed ? 'Confirmado' : 'Por confirmar'" :tone="session.state.account.email_confirmed ? 'success' : 'neutral'" /></dd></div>
        <div><dt>Respaldo personal</dt><dd><StatusBadge :label="session.state.account.personal_verified ? 'Verificado' : 'Sin respaldo todavía'" :tone="session.state.account.personal_verified ? 'success' : 'neutral'" /></dd></div>
      </dl>
      <p class="identity-fine-print">Confirmar tu correo y recibir un respaldo personal son procesos distintos. Los méritos del perfil los declara cada persona.</p>
      <div v-if="problem || confirmationSent" ref="summary" tabindex="-1">
        <InlineNotice v-if="problem" :title="problem.title" :message="problem.message" tone="danger" announce="assertive" />
        <InlineNotice v-else-if="confirmationSent" title="Solicitud recibida" message="Si procede, recibirás indicaciones en tu correo actual. La solicitud no garantiza su entrega ni concede un respaldo." tone="success" announce="polite" />
      </div>
      <BaseButton v-if="!session.state.account.email_confirmed" label="Solicitar confirmación de correo" :loading="confirmationBusy" :disabled="session.state.busy" loading-label="Procesando la solicitud…" @click="confirm" />
      <p class="identity-fine-print">Identificador de tu cuenta, por si una organización o tu facultad te lo pide: <code class="id-code">{{ session.state.account.id }}</code></p>
      <section class="account-organizations" aria-labelledby="account-org-title">
        <h2 id="account-org-title">Tus organizaciones</h2>
        <template v-if="session.state.access">
          <ul v-if="session.state.access.organization_contexts.length"><li v-for="organization in session.state.access.organization_contexts" :key="organization.representation_id"><strong>{{ organization.name }}</strong><span>{{ organization.capabilities.length ? 'Representación disponible' : 'Representación sin funciones disponibles en este momento' }}</span></li></ul>
          <p v-else>No tienes representaciones vigentes.</p>
          <InlineNotice v-for="(restriction, index) in session.state.access.restriction_summary" :key="index" title="Sobre tu acceso" :message="restriction" tone="warning" />
        </template>
        <InlineNotice v-else-if="session.state.accessUnavailable" title="No pudimos consultar tus funciones" message="Tu sesión está iniciada. Puedes volver a comprobar los respaldos y las representaciones disponibles." tone="warning" />
        <p v-else role="status">Consultando tus funciones…</p>
      </section>
      <div class="account-actions"><BaseButton label="Actualizar estado" variant="secondary" :disabled="confirmationBusy || session.state.busy" @click="session.refresh" /><BaseButton label="Cerrar sesión" variant="secondary" :loading="session.state.busy" @click="logout" /></div>
    </div>
  </IdentityFrame>
</template>
