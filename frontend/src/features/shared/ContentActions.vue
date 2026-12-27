<script setup lang="ts">
import { computed, ref } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import ActionNotice from './ActionNotice.vue';
import ConfirmDialog from './ConfirmDialog.vue';
import { business } from '../../api/business.ts';
import { highlight, receipt } from '../../api/contracts.ts';
import { useAction } from './loading.ts';
import { useIdentity } from '../identity/context.ts';
const props = defineProps<{ kind: 'opportunity' | 'publication'; id: string; highlighted: boolean }>();
const emit = defineEmits<{ changed: [] }>();
const { session } = useIdentity();
const can = (code: string) => session.state.access?.personal_capabilities.includes(code) ?? false;
const canReport = computed(() => can('moderation.report'));
const canHighlight = computed(() => can('publications.highlight') && !props.highlighted);
const open = ref(false);
const { busy, notice, errors, run, clear } = useAction();
const target = () => ({ kind: props.kind, id: props.id });
async function report(reason: string) {
  if (await run(() => business.create('reports/', receipt, { target: target(), reason }), { title: 'Reporte recibido', message: 'Lo revisará una persona autorizada. Puedes seguirlo en «Reportes y medidas».' })) open.value = false;
}
async function feature() {
  if (await run(() => business.create('governance/highlights/', highlight, { target: target() }), { title: 'Contenido destacado', message: 'Se identificará como destacado durante dos semanas.' })) emit('changed');
}
</script>

<template>
  <div v-if="canReport || canHighlight || notice" class="content-actions">
    <ActionNotice v-if="!open" :notice="notice" />
    <div class="button-row"><BaseButton v-if="canHighlight" label="Destacar" variant="secondary" size="small" :loading="busy && !open" @click="feature" /><BaseButton v-if="canReport" label="Reportar este contenido" variant="text" size="small" @click="clear(); open = true" /></div>
    <ConfirmDialog v-model="open" title="Reportar contenido" description="Explica qué ocurre. Un reporte no oculta el contenido ni sanciona a nadie por sí solo." action="Enviar reporte" reason="Motivo" :reason-error="errors.reason" :busy="busy" :notice="notice" @confirm="report" />
  </div>
</template>
