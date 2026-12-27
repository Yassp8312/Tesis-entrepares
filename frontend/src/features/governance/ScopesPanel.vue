<script setup lang="ts">
import { computed, reactive } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import SelectField from '../../components/SelectField.vue';
import TextField from '../../components/TextField.vue';
import ActionNotice from '../shared/ActionNotice.vue';
import AsyncState from '../shared/AsyncState.vue';
import CatalogPicker from '../shared/CatalogPicker.vue';
import { business } from '../../api/business.ts';
import { scope } from '../../api/contracts.ts';
import type { Scope } from '../../api/contracts.ts';
import { find, scopeKinds } from '../shared/labels.ts';
import { useAction } from '../shared/loading.ts';
import { useScopes } from './scopes.ts';
const { rows, options, loading, problem, data, reload } = useScopes();
const form = reactive({ parent: '', institution: null as { id: string; name: string } | null, name: '', kind: '' });
const { busy, notice, errors, run } = useAction();
const tree = computed(() => {
  const result: { row: Scope; depth: number }[] = [];
  const visit = (parent: string | null, depth: number) => { for (const row of rows.value) if (row.parent_id === parent && depth < 10) { result.push({ row, depth }); visit(row.id, depth + 1); } };
  visit(null, 0); return result;
});
async function add() {
  const parent = rows.value.find(item => item.id === form.parent);
  const institution = parent?.institution_id ?? form.institution?.id;
  if (!institution) { errors.value = { institution_id: 'Elige un ámbito superior o una institución.' }; return; }
  if (!form.kind) { errors.value = { kind: 'Elige el tipo de ámbito.' }; return; }
  if (await run(() => business.create('governance/academic-scopes/', scope, { institution_id: institution, parent_id: parent?.id ?? null, name: form.name.trim(), kind: form.kind }), { title: 'Ámbito creado', message: 'Ya puede usarse para verificar y delegar.' })) { form.name = ''; await reload(); }
}
</script>

<template>
  <div class="stack"><ActionNotice :notice="notice" /><AsyncState :loading="loading" :problem="problem" :has-data="!!data" :empty="!tree.length" empty-title="Todavía no hay ámbitos." @retry="reload"><ul class="record-list record-list--tight"><li v-for="{ row, depth } in tree" :key="row.id" :class="`depth-${Math.min(depth, 4)}`"><strong>{{ row.name }}</strong><span class="muted">{{ find(scopeKinds, row.kind) }}</span></li></ul></AsyncState>
    <form class="long-form" novalidate @submit.prevent="add"><section><h2>Añadir ámbito</h2><SelectField v-model="form.parent" label="Ámbito superior" placeholder="Ninguno: es la raíz de una institución" :options="options" :error="errors.parent_id" /><CatalogPicker v-if="!form.parent" v-model="form.institution" kind="institutions" label="Institución" required :error="errors.institution_id" /><TextField v-model="form.name" label="Nombre" required maxlength="200" :error="errors.name" /><SelectField v-model="form.kind" label="Tipo" :options="scopeKinds" required :error="errors.kind" /><div class="form-actions"><BaseButton type="submit" label="Crear ámbito" :loading="busy" /></div></section></form></div>
</template>
