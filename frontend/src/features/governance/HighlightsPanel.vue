<script setup lang="ts">
import { ref } from 'vue';
import { RouterLink } from 'vue-router';
import BaseButton from '../../components/BaseButton.vue';
import StatusBadge from '../../components/StatusBadge.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import ConfirmDialog from '../shared/ConfirmDialog.vue';
import PagerNav from '../shared/PagerNav.vue';
import { business } from '../../api/business.ts';
import { highlight } from '../../api/contracts.ts';
import type { Infer } from '../../api/shape.ts';
import { day } from '../shared/labels.ts';
import { useAction, useList } from '../shared/loading.ts';
type Row = Infer<typeof highlight>;
const list = useList((page, signal) => business.list('governance/highlights/', highlight, { query: { page }, signal }));
const { busy, notice, run, clear } = useAction(); const selected = ref<Row | null>(null);
const active = (item: Row) => !item.revoked_at && (!item.ends_at || Date.parse(item.ends_at) > Date.now());
async function revoke(reason: string) {
  const id = selected.value!.id;
  if (await run(() => business.act(`governance/highlights/${id}/revoke/`, highlight, { reason }), { title: 'Destacado retirado', message: 'El contenido sigue publicado.' })) await list.reload();
  selected.value = null;
}
</script>

<template>
  <div class="stack"><p class="muted">Para destacar, abre la oportunidad o la novedad y elige «Destacar». Dura dos semanas.</p><ActionNotice :notice="notice" /><AsyncState :loading="list.loading.value" :problem="list.problem.value" :has-data="!!list.data.value" :empty="!list.items.value.length" empty-title="No hay contenido destacado." @retry="list.reload"><ul class="record-list"><li v-for="item in list.items.value" :key="item.id"><div class="record-head"><RouterLink :to="item.opportunity_id ? `/oportunidades/${item.opportunity_id}` : `/novedades/${item.publication_id}`">{{ item.opportunity_id ? 'Abrir oportunidad' : 'Abrir publicación' }}</RouterLink><StatusBadge :label="active(item) ? 'Vigente' : 'Terminado'" :tone="active(item) ? 'success' : 'neutral'" /></div><p class="muted">Desde el {{ day(item.starts_at) }}<template v-if="item.ends_at"> · hasta el {{ day(item.ends_at) }}</template></p><BaseButton v-if="active(item)" label="Retirar destacado" variant="text" size="small" @click="clear(); selected = item" /></li></ul><PagerNav v-model:page="list.page.value" :pages="list.pages.value" /></AsyncState>
    <ConfirmDialog v-if="selected" :model-value="true" title="¿Retirar el destacado?" action="Retirar" danger reason="Motivo" :busy="busy" @update:model-value="selected = null" @confirm="revoke" /></div>
</template>
