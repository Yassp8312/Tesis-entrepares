<script setup lang="ts">
import { reactive } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import CheckboxField from '../../components/CheckboxField.vue';
import SelectField from '../../components/SelectField.vue';
import TextAreaField from '../../components/TextAreaField.vue';
import TextField from '../../components/TextField.vue';
import ContactsEditor from '../shared/ContactsEditor.vue';
import type { ContactDraft } from '../shared/ContactsEditor.vue';
import type { JsonValue } from '../../api/client.ts';
import type { OpportunityManaged } from '../../api/contracts.ts';
import { coverages, currencies, payments } from '../shared/labels.ts';
import { optional } from '../shared/loading.ts';
import type { FieldErrors } from '../shared/problems.ts';
const props = defineProps<{ initial?: OpportunityManaged; errors: FieldErrors; busy: boolean; action: string }>();
const emit = defineEmits<{ submit: [value: Record<string, JsonValue>]; invalid: [errors: FieldErrors] }>();
const source = props.initial;
const form = reactive({
  title: source?.title ?? '', description: source?.description ?? '', area: source?.area ?? '', responsible_label: source?.responsible_label ?? '',
  needs: source?.needs.map(item => ({ ...item })) ?? [{ description: '', discipline_id: null as string | null }],
  contacts: (source?.public_contacts.map(item => ({ kind: item.kind, value: item.value, label: item.label ?? '', is_visible: true })) ?? [{ kind: 'email', value: '', label: '', is_visible: true }]) as ContactDraft[],
  funded: !!source?.funding, amount: source?.funding?.estimated_amount.replace('.', ',') ?? '', currency: source?.funding?.currency_code ?? 'CUP', coverage: source?.funding?.coverage as string ?? 'collaboration', payment: source?.funding?.payment_kind as string ?? 'one_off', detail: source?.funding?.payment_detail ?? '', accepted: !!source,
});
function submit() {
  const local: FieldErrors = {};
  const [whole, cents = ''] = form.amount.trim().replace(/\s/g, '').replace(',', '.').split('.');
  if (form.funded && (!/^(0|[1-9]\d{0,15})$/.test(whole) || !/^\d{0,2}$/.test(cents))) local['funding.estimated_amount'] = 'Escribe un monto, por ejemplo 2500 o 2500,50.';
  if (form.funded && form.payment === 'other' && !form.detail.trim()) local['funding.payment_detail'] = 'Explica la modalidad o el período de pago.';
  if (!form.accepted) local.accepted = 'Confirma que entiendes que el contacto será público.';
  if (Object.keys(local).length) { emit('invalid', local); return; }
  emit('submit', {
    title: form.title.trim(), description: form.description.trim(), area: form.area.trim(), responsible_label: form.responsible_label.trim(),
    needs: form.needs.map(item => ({ description: item.description.trim(), discipline_id: item.discipline_id })),
    funding: form.funded ? { estimated_amount: `${whole}.${cents.padEnd(2, '0')}`, currency_code: form.currency, coverage: form.coverage, payment_kind: form.payment, payment_detail: optional(form.detail) } : null,
    public_contacts: form.contacts.map(item => ({ kind: item.kind, value: item.value.trim(), label: optional(item.label) })),
  });
}
</script>

<template>
  <form class="long-form" novalidate @submit.prevent="submit">
    <slot />
    <section><h2>El proyecto</h2>
      <TextField v-model="form.title" label="Título" required maxlength="200" :error="errors.title" />
      <TextAreaField v-model="form.description" label="Qué quieres hacer" hint="El problema, lo que ya existe y qué falta." :rows="6" required maxlength="10000" :error="errors.description" />
      <TextField v-model="form.area" label="Área" hint="Por ejemplo, «Informática y medio ambiente»." required maxlength="150" :error="errors.area" />
    </section>
    <section><h2>A quién buscas</h2>
      <div v-for="(need, index) in form.needs" :key="index" class="row-card">
        <TextAreaField v-model="need.description" :label="`Necesidad ${index + 1}`" :rows="2" hint="Un conocimiento, un perfil o una tarea." required maxlength="5000" :error="errors[`needs[${index}].description`] ?? errors[`needs[${index}]`]" />
        <BaseButton v-if="form.needs.length > 1" :label="`Quitar necesidad ${index + 1}`" variant="text" size="small" @click="form.needs.splice(index, 1)" />
      </div>
      <p v-if="errors.needs" class="ep-field-error" role="alert">{{ errors.needs }}</p>
      <BaseButton v-if="form.needs.length < 100" label="Añadir otra necesidad" variant="secondary" size="small" icon="mas" @click="form.needs.push({ description: '', discipline_id: null })" />
    </section>
    <section><h2>Financiación</h2>
      <CheckboxField v-model="form.funded" label="Esta oportunidad tiene financiación" hint="Es un estimado que declaras tú. Entrepares no cobra ni paga." />
      <div v-if="form.funded" class="field-grid">
        <TextField v-model="form.amount" label="Monto estimado" inputmode="decimal" required :error="errors['funding.estimated_amount']" />
        <SelectField v-model="form.currency" label="Moneda" :options="currencies" required :error="errors['funding.currency_code']" />
        <SelectField v-model="form.coverage" label="Alcance" :options="coverages" required /><SelectField v-model="form.payment" label="Modalidad" :options="payments" required />
        <TextAreaField v-model="form.detail" label="Detalle del pago" :rows="2" :required="form.payment === 'other'" maxlength="5000" :error="errors['funding.payment_detail']" />
      </div>
    </section>
    <section><h2>Contacto público</h2>
      <TextField v-model="form.responsible_label" label="Responsable de contacto" hint="El nombre que verá quien quiera escribirte." required maxlength="200" :error="errors.responsible_label" />
      <ContactsEditor v-model="form.contacts" :errors="errors" path="public_contacts" />
      <CheckboxField v-model="form.accepted" label="Entiendo que cualquier visitante verá este contacto" /><p v-if="errors.accepted" class="ep-field-error" role="alert">{{ errors.accepted }}</p>
    </section>
    <div class="form-actions"><BaseButton type="submit" :label="action" :loading="busy" loading-label="Guardando…" /></div>
  </form>
</template>
