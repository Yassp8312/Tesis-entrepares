<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue';
import { RouterLink } from 'vue-router';
import BaseButton from '../../components/BaseButton.vue';
import BrandIcon from '../../components/BrandIcon.vue';
import TextField from '../../components/TextField.vue';
import TextAreaField from '../../components/TextAreaField.vue';
import InlineNotice from '../../components/InlineNotice.vue';
import IdentityFrame from './IdentityFrame.vue';
import { acceptedMessage, emptyValues, identitySubmission, screenFor, validateIdentity } from './presentation.ts';
import type { IdentityErrors, IdentityFlow, IdentityProblem, IdentityState, IdentitySubmission } from './presentation.ts';

defineOptions({ inheritAttrs: false });
const props = withDefaults(defineProps<{
  flow: IdentityFlow; state?: IdentityState; problem?: IdentityProblem;
  hasLink?: boolean; manualRecoveryAvailable?: boolean;
}>(), { state: 'ready', hasLink: false, manualRecoveryAvailable: false });
const emit = defineEmits<{ submit: [submission: IdentitySubmission]; edit: [] }>();
const copy = computed(() => screenFor(props.flow));
const values = reactive(emptyValues());
const localErrors = ref<IdentityErrors>({});
const edited = ref(false);
const showPassword = ref(false);
const form = ref<HTMLFormElement | null>(null);
const summary = ref<HTMLElement | null>(null);
const emitting = ref(false);
const busy = computed(() => props.state === 'submitting' || emitting.value);
const linked = computed(() => ['confirm-email', 'reset-password'].includes(props.flow));
const linkFailed = computed(() => ['invalid-link', 'expired-link', 'unavailable-link'].includes(props.state));
const missingLink = computed(() => linked.value && !props.hasLink && !linkFailed.value);
const unavailable = computed(() => props.flow === 'recover-account' && !props.manualRecoveryAvailable);
const done = computed(() => !unavailable.value && ['accepted', 'success'].includes(props.state));
const errors = computed(() => ({ ...(edited.value ? {} : props.problem?.fields), ...localErrors.value }));
const emailField = computed(() => props.flow === 'recover-account' ? 'claimed_email' : 'email');
const passwordField = computed(() => props.flow === 'reset-password' ? 'new_password' : 'password');
const wantsEmail = computed(() => !['confirm-email', 'reset-password'].includes(props.flow));
const wantsPassword = computed(() => ['register', 'login', 'reset-password'].includes(props.flow));
const newPassword = computed(() => props.flow !== 'login');
const successTitle = computed(() => props.state === 'accepted' ? 'Solicitud recibida' : props.flow === 'confirm-email' ? 'Correo confirmado' : props.flow === 'reset-password' ? 'Contraseña actualizada' : 'Has iniciado sesión');
const successText = computed(() => props.state === 'accepted' ? acceptedMessage(props.flow) : props.flow === 'confirm-email' ? 'Ya se confirmó el control de tu correo. Esto no inicia una sesión ni respalda los méritos declarados en tu perfil.' : props.flow === 'reset-password' ? 'Ya puedes entrar con tu nueva contraseña.' : 'Tu sesión está iniciada. El acceso a cada función depende de tus permisos vigentes.');
const linkTitle = computed(() => props.state === 'expired-link' ? 'Este enlace ha caducado' : props.state === 'invalid-link' ? 'No podemos utilizar este enlace' : 'Este enlace ya no está disponible');

watch(values, () => { localErrors.value = {}; edited.value = true; emit('edit'); });
watch(() => props.flow, () => { Object.assign(values, emptyValues()); showPassword.value = false; localErrors.value = {}; });
watch(() => props.problem, () => { edited.value = false; });
watch(() => props.state, async state => {
  if (['accepted', 'success'].includes(state)) { Object.assign(values, emptyValues()); showPassword.value = false; }
  if (['accepted', 'success', 'error'].includes(state)) { await nextTick(); summary.value?.focus(); }
});

async function submit() {
  if (busy.value || done.value || linkFailed.value || unavailable.value || (linked.value && !props.hasLink)) return;
  localErrors.value = validateIdentity(props.flow, values);
  if (Object.keys(localErrors.value).length) {
    await nextTick();
    form.value?.querySelector<HTMLInputElement>('[aria-invalid="true"]')?.focus();
    return;
  }
  emitting.value = true;
  emit('submit', identitySubmission(props.flow, values));
  await nextTick();
  emitting.value = false;
}
</script>

<template>
  <IdentityFrame :number="copy.number">
    <p class="eyebrow identity-kicker">TU ESPACIO EN ENTREPARES</p>
    <h1 id="identity-title">{{ copy.title }}</h1>
    <p class="identity-intro">{{ copy.intro }}</p>

    <div v-if="done" ref="summary" tabindex="-1" class="identity-result" role="status" aria-live="polite">
      <BrandIcon name="comprobar" /><h2>{{ successTitle }}</h2><p>{{ successText }}</p>
      <RouterLink class="ep-button ep-button--primary" :to="flow === 'login' ? '/mi-cuenta' : '/entrar'">{{ flow === 'login' ? 'Ver mi cuenta' : 'Ir a entrar' }}</RouterLink>
      <RouterLink v-if="state === 'accepted' && flow === 'register'" class="text-link" to="/recuperar-acceso">Opciones para recuperar el acceso</RouterLink>
    </div>

    <div v-else-if="linkFailed || (linked && !hasLink)" class="identity-result">
      <BrandIcon name="tiempo" /><h2>{{ missingLink ? 'Necesitas el enlace de tu correo' : linkTitle }}</h2>
      <p>{{ missingLink ? 'Abre el enlace que recibiste por correo para continuar. Visitar esta página por sí solo no confirma el correo ni cambia la contraseña.' : 'No se ha completado la operación con este enlace. Puede haber caducado, haberse utilizado o haber sido sustituido.' }}</p>
      <RouterLink class="ep-button ep-button--primary" :to="flow === 'reset-password' ? '/recuperar-acceso' : '/entrar'">{{ flow === 'reset-password' ? 'Solicitar otro enlace' : 'Volver a entrar' }}</RouterLink>
    </div>

    <div v-else-if="unavailable" class="identity-result">
      <BrandIcon name="candado" /><h2>Esta vía todavía no está disponible</h2>
      <p>La recuperación sin acceso al correo requiere una revisión privada de identidad. Cuando esta vía esté habilitada, podrás presentar tu solicitud aquí.</p>
      <RouterLink class="ep-button ep-button--primary" to="/recuperar-acceso">Volver a las opciones de acceso</RouterLink>
    </div>

    <form v-else ref="form" class="identity-form" method="post" novalidate :aria-busy="busy" @submit.prevent="submit">
      <div v-if="state === 'error' && problem" ref="summary" tabindex="-1">
        <InlineNotice :title="problem.title" :message="problem.message" tone="danger" announce="assertive" />
      </div>
      <fieldset :disabled="busy">
        <legend class="identity-visually-hidden">{{ copy.title }}</legend>
        <TextField v-if="wantsEmail" v-model="values.email" :id="`identity-${emailField}`" :name="emailField" label="Correo electrónico" type="email" autocomplete="username" inputmode="email" autocapitalize="none" :spellcheck="false" maxlength="254" required
          :hint="flow === 'register' ? 'Puedes usar un correo personal o institucional al que tengas acceso.' : flow === 'recover-account' ? 'Indica el correo con el que creaste la cuenta.' : 'El correo con el que creaste tu cuenta.'" :error="errors[emailField]" />
        <template v-if="wantsPassword">
          <TextField v-model="values.password" :id="`identity-${passwordField}`" :name="passwordField" :label="flow === 'reset-password' ? 'Nueva contraseña' : 'Contraseña'" :type="showPassword ? 'text' : 'password'" :autocomplete="newPassword ? 'new-password' : 'current-password'" autocapitalize="none" :spellcheck="false" maxlength="128" required
            :hint="newPassword ? 'Usa una contraseña larga, difícil de adivinar y distinta a tus datos personales. Hasta 128 caracteres.' : 'Escribe tu contraseña sin compartirla con nadie.'" :error="errors[passwordField]" />
          <TextField v-if="newPassword" v-model="values.repeat_password" id="identity-repeat_password" name="repeat_password" label="Repite la contraseña" :type="showPassword ? 'text' : 'password'" autocomplete="new-password" autocapitalize="none" :spellcheck="false" maxlength="128" required hint="Vuelve a escribirla para comprobar que coinciden." :error="errors.repeat_password" />
          <button type="button" class="identity-password-toggle" :aria-pressed="showPassword" :aria-controls="`identity-${passwordField}${newPassword ? ' identity-repeat_password' : ''}`" @click="showPassword = !showPassword">{{ showPassword ? 'Ocultar contraseña' : 'Mostrar contraseña' }}</button>
        </template>
        <template v-if="flow === 'recover-account'">
          <TextField v-model="values.reply_contact" id="identity-reply_contact" name="reply_contact" label="Nuevo correo para recuperar el acceso" type="email" autocomplete="email" inputmode="email" autocapitalize="none" :spellcheck="false" maxlength="254" required hint="Un correo al que tengas acceso. Su control deberá comprobarse durante la revisión privada; aportarlo no autoriza el cambio de cuenta." :error="errors.reply_contact" />
          <TextAreaField v-model="values.statement" id="identity-statement" name="statement" label="¿Qué ha ocurrido?" maxlength="5000" required hint="Explica tu situación. No incluyas contraseñas, códigos de acceso o documentos privados. Hasta 5000 caracteres." :error="errors.statement" />
        </template>
        <p v-if="flow === 'confirm-email'" class="identity-context"><BrandIcon name="correo" />Al continuar se comprobará el enlace de tu correo. Abrirlo no confirma automáticamente la cuenta.</p>
        <RouterLink v-if="flow === 'login'" class="text-link identity-recovery-link" to="/recuperar-acceso">¿Olvidaste tu contraseña?</RouterLink>
        <BaseButton type="submit" :label="copy.action" icon="flecha" :loading="busy" :loading-label="copy.sending" />
      </fieldset>
      <p v-if="busy" class="identity-status" role="status" aria-live="polite">{{ copy.sending }} No necesitas enviar otra solicitud.</p>
      <p v-if="flow === 'register'" class="identity-fine-print">Crear la cuenta no inicia sesión ni concede verificación institucional. Tu correo debe confirmarse.</p>
      <p v-if="flow === 'request-reset'" class="identity-fine-print">La respuesta será la misma exista o no una cuenta con ese correo.</p>
    </form>

    <div class="identity-alternative" v-if="!done && !unavailable && !linkFailed && !(linked && !hasLink)">
      <p v-if="flow === 'register'">¿Ya tienes una cuenta? <RouterLink to="/entrar">Entra aquí</RouterLink></p>
      <p v-else-if="flow === 'login'">¿Es tu primera vez? <RouterLink to="/registro">Crea tu cuenta</RouterLink></p>
      <p v-else-if="flow === 'request-reset'"><RouterLink to="/entrar">Volver a entrar</RouterLink><br /><RouterLink v-if="manualRecoveryAvailable" to="/recuperacion-sin-correo">Ya no tengo acceso a ese correo</RouterLink></p>
      <p v-else-if="flow === 'recover-account'"><RouterLink to="/recuperar-acceso">Prefiero recuperar el acceso por correo</RouterLink></p>
      <p v-else><RouterLink to="/entrar">Volver a entrar</RouterLink></p>
    </div>
  </IdentityFrame>
</template>
