<script setup lang="ts">
import { ref } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import ConfirmDialog from '../shared/ConfirmDialog.vue';
import PagerNav from '../shared/PagerNav.vue';
import { business } from '../../api/business.ts';
import { researcherAward } from '../../api/contracts.ts';
import type { Infer } from '../../api/shape.ts';
import { day } from '../shared/labels.ts';
import { useAction, useList } from '../shared/loading.ts';
defineProps<{ nameOf: (id: string | null) => string }>();
const list = useList((page, signal) => business.list('academic/researcher-awards/', researcherAward, { query: { page }, signal }));
const selected = ref<Infer<typeof researcherAward> | null>(null);
const { busy, notice, errors, run, clear } = useAction();
async function end(reason: string) {
  const id = selected.value!.id;
  if (await run(() => business.act(`academic/researcher-awards/${id}/end/`, researcherAward, { reason }), { title: 'Distinción retirada', message: 'Ya no aparece en el perfil. El historial se conserva.' })) { selected.value = null; await list.reload(); }
}
defineExpose({ reload: list.reload });
</script>

<template>
  <h2>Distinciones concedidas</h2><ActionNotice v-if="!selected" :notice="notice" />
  <AsyncState :loading="list.loading.value" :problem="list.problem.value" :has-data="!!list.data.value" :empty="!list.items.value.length" empty-title="No hay distinciones en tu ámbito." @retry="list.reload"><ul class="record-list"><li v-for="item in list.items.value" :key="item.id"><div class="record-head"><strong>{{ nameOf(item.academic_scope_id) }}</strong><StatusBadge :label="item.ended_at ? 'Retirada' : 'Vigente'" :tone="item.ended_at ? 'neutral' : 'success'" /></div><p class="muted">Desde el {{ day(item.awarded_at) }}<template v-if="item.ended_at"> · hasta el {{ day(item.ended_at) }}</template> · Cuenta <code class="id-code">{{ item.account_id }}</code></p><p class="preserve">{{ item.justification }}</p><BaseButton v-if="!item.ended_at" label="Retirar distinción" variant="text" size="small" @click="clear(); selected = item" /></li></ul><PagerNav v-model:page="list.page.value" :pages="list.pages.value" /></AsyncState>
  <ConfirmDialog v-if="selected" :model-value="true" title="¿Retirar esta distinción?" description="Desaparece del perfil. La persona conserva su verificación y puedes concederla de nuevo." action="Retirar" danger reason="Motivo" :reason-error="errors.reason" :busy="busy" :notice="notice" @update:model-value="selected = null" @confirm="end" />
</template>
