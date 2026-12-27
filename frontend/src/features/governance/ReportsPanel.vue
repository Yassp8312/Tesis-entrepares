<script setup lang="ts">
import { computed, ref } from 'vue';
import { RouterLink } from 'vue-router';
import BaseButton from '../../components/BaseButton.vue';
import SelectField from '../../components/SelectField.vue';
import TextAreaField from '../../components/TextAreaField.vue';
import TextField from '../../components/TextField.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import PagerNav from '../shared/PagerNav.vue';
import MeasureEditor from './MeasureEditor.vue';
import { business } from '../../api/business.ts';
import { auditEvent, moderationDecision, report } from '../../api/contracts.ts';
import { isUuid } from '../../api/errors.ts';
import type { Infer } from '../../api/shape.ts';
import { day } from '../shared/labels.ts';
import { useAction, useList } from '../shared/loading.ts';
import { useIdentity } from '../identity/context.ts';
import { emptyMeasure, measureBody, measureProblems } from './measures.ts';
type Row = Infer<typeof report>;
const { session } = useIdentity();
const list = useList((page, signal) => business.list('administration/reports/', report, { query: { page }, signal }));
const { busy, notice, errors, run, clear } = useAction();
const selected = ref<Row | null>(null); const outcome = ref(''); const action = ref('none'); const reason = ref(''); const account = ref(''); const measure = ref(emptyMeasure()); const located = ref(false);
const link = (item: Row) => item.opportunity_id ? `/oportunidades/${item.opportunity_id}` : `/novedades/${item.publication_id}`;
const audits = computed(() => session.state.access?.personal_capabilities.includes('audit.read') ?? false);
async function open(item: Row) {
  clear(); selected.value = item; outcome.value = ''; action.value = 'none'; reason.value = ''; account.value = ''; measure.value = emptyMeasure(); located.value = false;
  if (!audits.value) return;
  // El reporte no expone a su autor: quien además consulta el historial obtiene la cuenta de ahí.
  const code = item.opportunity_id ? 'opportunities.publish' : 'publications.publish';
  try {
    const events = await business.list('administration/audit-events/', auditEvent, { query: { resource_id: (item.opportunity_id ?? item.publication_id)!, action_code: code } });
    const author = events.results[0]?.actor_account_id;
    if (author && selected.value?.id === item.id) { account.value = author; located.value = true; }
  } catch { /* Se puede escribir el identificador. */ }
}
async function decide() {
  const violation = outcome.value === 'violation'; const local: Record<string, string> = {};
  if (!outcome.value) local.outcome = 'Elige un resultado.'; if (!reason.value.trim()) local.reason = 'Escribe el motivo.';
  if (violation) { Object.assign(local, measureProblems(measure.value, account.value.trim())); if (measure.value.kind && account.value.trim() && !isUuid(account.value.trim())) local.account = 'El identificador no es válido.'; }
  if (Object.keys(local).length) { errors.value = local; notice.value = { title: 'Revisa los datos', message: 'Corrige los campos indicados.', tone: 'danger' }; return; }
  const id = selected.value!.id;
  const done = await run(() => business.act(`administration/reports/${id}/decision/`, moderationDecision, { outcome: outcome.value, reason: reason.value.trim(), content_action: violation ? action.value : 'none', measures: violation && measure.value.kind ? [measureBody(measure.value, account.value.trim())] : [] }), { title: 'Decisión registrada', message: 'El reporte quedó resuelto.' });
  if (done) { selected.value = null; await list.reload(); }
}
</script>

<template>
  <div class="stack"><ActionNotice :notice="notice" />
    <form v-if="selected" class="long-form" novalidate @submit.prevent="decide"><section><h2>Resolver reporte</h2><p class="preserve quote">{{ selected.reason }}</p><RouterLink :to="link(selected)" target="_blank">Abrir el contenido reportado en otra pestaña</RouterLink>
      <SelectField v-model="outcome" label="Resultado" required :options="[{ value: 'no_violation', label: 'No hay infracción' }, { value: 'violation', label: 'Hay infracción' }]" :error="errors.outcome" /><TextAreaField v-model="reason" label="Motivo" required maxlength="5000" :error="errors.reason" />
      <template v-if="outcome === 'violation'"><SelectField v-model="action" label="Qué hacer con el contenido" required :options="[{ value: 'none', label: 'Dejarlo visible' }, { value: 'hide', label: 'Ocultarlo' }, { value: 'remove', label: 'Retirarlo para siempre' }]" hint="Lo oculto se puede volver a mostrar. Lo retirado, no." :error="errors.content_action" /><TextField v-model="account" label="Cuenta que publicó" :hint="located ? 'Obtenida del historial de decisiones.' : 'Hace falta solo si aplicas una medida.'" maxlength="36" :error="errors.account ?? errors['measures[0].account_id']" /><MeasureEditor v-model="measure" :errors="errors" path="measures[0]" optional /></template>
      <div class="form-actions"><BaseButton label="Volver" variant="secondary" @click="selected = null; clear()" /><BaseButton type="submit" label="Registrar decisión" :loading="busy" /></div></section></form>
    <AsyncState v-else :loading="list.loading.value" :problem="list.problem.value" :has-data="!!list.data.value" :empty="!list.items.value.length" empty-title="No hay reportes pendientes." @retry="list.reload"><ul class="record-list"><li v-for="item in list.items.value" :key="item.id"><div class="record-head"><strong>{{ item.opportunity_id ? 'Oportunidad' : 'Publicación' }}</strong><span class="muted">{{ day(item.created_at) }}</span></div><p class="preserve">{{ item.reason }}</p><BaseButton label="Resolver" size="small" variant="secondary" @click="open(item)" /></li></ul><PagerNav v-model:page="list.page.value" :pages="list.pages.value" /></AsyncState></div>
</template>
