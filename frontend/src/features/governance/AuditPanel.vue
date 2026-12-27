<script setup lang="ts">
import { reactive, ref } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import TextField from '../../components/TextField.vue';
import AsyncState from '../shared/AsyncState.vue';
import PagerNav from '../shared/PagerNav.vue';
import { business } from '../../api/business.ts';
import { auditEvent } from '../../api/contracts.ts';
import { isUuid } from '../../api/errors.ts';
import { moment } from '../shared/labels.ts';
import { useList } from '../shared/loading.ts';
const form = reactive({ resource: '', action: '' }); const applied = ref<Record<string, string>>({}); const error = ref('');
const list = useList((page, signal) => business.list('administration/audit-events/', auditEvent, { query: { ...applied.value, page }, signal }), [applied]);
function search() { const resource = form.resource.trim(); error.value = resource && !isUuid(resource) ? 'El identificador no es válido.' : ''; if (!error.value) applied.value = { resource_id: resource, action_code: form.action.trim() }; }
</script>

<template>
  <div class="stack"><form class="search-bar" role="search" @submit.prevent="search"><div class="search-grid search-grid--two"><TextField v-model="form.resource" label="Identificador del elemento" maxlength="36" :error="error" /><TextField v-model="form.action" label="Acción" hint="Por ejemplo, opportunities.publish" maxlength="80" /></div><div class="search-actions search-actions--end"><BaseButton type="submit" label="Filtrar" icon="filtro" /></div></form>
    <AsyncState :loading="list.loading.value" :problem="list.problem.value" :has-data="!!list.data.value" :empty="!list.items.value.length" empty-title="No hay eventos con esos filtros." @retry="list.reload"><ul class="record-list"><li v-for="item in list.items.value" :key="item.id"><div class="record-head"><code>{{ item.action_code }}</code><span class="muted">{{ moment(item.occurred_at) }}</span></div><p class="muted">{{ item.actor_kind === 'system' ? 'Tarea automática' : 'Cuenta' }} <code v-if="item.actor_account_id" class="id-code">{{ item.actor_account_id }}</code></p><p v-if="item.reason" class="preserve">{{ item.reason }}</p><details class="technical"><summary>Detalle</summary><p>{{ item.resource_kind }} <code class="id-code">{{ item.resource_id }}</code></p><pre v-if="item.before_state || item.after_state">{{ JSON.stringify({ antes: item.before_state, después: item.after_state }, null, 2) }}</pre></details></li></ul><PagerNav v-model:page="list.page.value" :pages="list.pages.value" /></AsyncState></div>
</template>
