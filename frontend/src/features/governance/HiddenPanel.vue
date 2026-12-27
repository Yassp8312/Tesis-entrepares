<script setup lang="ts">
import { ref } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import SelectField from '../../components/SelectField.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import ConfirmDialog from '../shared/ConfirmDialog.vue';
import PagerNav from '../shared/PagerNav.vue';
import { business } from '../../api/business.ts';
import { hiddenContent, restoredContent } from '../../api/contracts.ts';
import type { Infer } from '../../api/shape.ts';
import { day, summary } from '../shared/labels.ts';
import { useAction, useList } from '../shared/loading.ts';
const kind = ref('opportunity');
const list = useList((page, signal) => business.list('administration/hidden-content/', hiddenContent, { query: { page, kind: kind.value }, signal }), [kind]);
const selected = ref<Infer<typeof hiddenContent> | null>(null);
const { busy, notice, errors, run, clear } = useAction();
async function restore(reason: string) {
  const { kind: type, id } = selected.value!;
  if (await run(() => business.act('administration/hidden-content/restore/', restoredContent, { target: { kind: type, id }, reason }), { title: 'Contenido restaurado', message: 'Vuelve a ser visible mientras siga vigente.' })) {
    selected.value = null;
    if (list.items.value.length === 1 && list.page.value > 1) list.page.value--; else await list.reload();
  }
}
</script>

<template>
  <div class="stack"><ActionNotice v-if="!selected" :notice="notice" /><SelectField v-model="kind" class="context-field" label="Tipo de contenido" required :options="[{ value: 'opportunity', label: 'Oportunidades' }, { value: 'publication', label: 'Novedades y eventos' }]" />
    <AsyncState :loading="list.loading.value" :problem="list.problem.value" :has-data="!!list.data.value" :empty="!list.items.value.length" empty-title="No hay contenido oculto." @retry="list.reload"><ul class="record-list"><li v-for="item in list.items.value" :key="item.id"><div class="record-head"><strong>{{ item.title }}</strong><span class="muted">Oculto el {{ day(item.hidden_at) }}</span></div><p class="preserve">{{ summary(item.text, 400) }}</p><p class="preserve"><strong>Motivo:</strong> {{ item.reason }}</p><BaseButton label="Volver a mostrar" :aria-label="`Volver a mostrar ${item.title}`" size="small" variant="secondary" @click="clear(); selected = item" /></li></ul><PagerNav v-model:page="list.page.value" :pages="list.pages.value" /></AsyncState>
    <ConfirmDialog v-if="selected" :model-value="true" title="¿Volver a mostrar este contenido?" description="Las medidas aplicadas a la persona no cambian. Se retiran cuando pide una revisión y se acepta." action="Volver a mostrar" reason="Motivo" :reason-error="errors.reason" :busy="busy" :notice="notice" @update:model-value="selected = null" @confirm="restore" /></div>
</template>
