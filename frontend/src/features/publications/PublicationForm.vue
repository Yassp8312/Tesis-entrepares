<script setup lang="ts">
import { reactive } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import SelectField from '../../components/SelectField.vue';
import TextAreaField from '../../components/TextAreaField.vue';
import TextField from '../../components/TextField.vue';
import type { JsonValue } from '../../api/client.ts';
import type { PublicationManaged } from '../../api/contracts.ts';
import { contactKinds, eventModes, time } from '../shared/labels.ts';
import { optional } from '../shared/loading.ts';
import type { FieldErrors } from '../shared/problems.ts';
const props = defineProps<{ initial?: PublicationManaged; errors: FieldErrors; busy: boolean; action: string }>();
const emit = defineEmits<{ submit: [value: Record<string, JsonValue>]; invalid: [errors: FieldErrors] }>();
const source = props.initial; const event = source?.event;
const form = reactive({ kind: source?.kind as string ?? 'news', title: source?.title ?? '', body: source?.body ?? '', date: event?.event_date ?? '', hour: event?.start_time ? time(event.start_time) : '', mode: event?.mode as string ?? 'in_person', venue: event?.venue ?? '', url: event?.participation_url ?? '', contactKind: event?.contact?.kind as string ?? 'email', contact: event?.contact?.value ?? '', contactLabel: event?.contact?.label ?? '' });
function submit() {
  const local: FieldErrors = {}; const isEvent = form.kind === 'event';
  if (isEvent && !/^\d{4}-\d{2}-\d{2}$/.test(form.date.trim())) local['event.event_date'] = 'Usa año-mes-día, por ejemplo 2027-03-15.';
  if (isEvent && form.hour && !/^([01]\d|2[0-3]):[0-5]\d$/.test(form.hour.trim())) local['event.start_time'] = 'Usa horas y minutos, por ejemplo 15:30.';
  if (isEvent && form.mode !== 'online' && !form.venue.trim()) local['event.venue'] = 'Indica el lugar del evento.';
  if (isEvent && !form.url.trim() && !form.contact.trim()) local['event.contact'] = 'Indica un enlace o un contacto para participar.';
  if (Object.keys(local).length) { emit('invalid', local); return; }
  emit('submit', { kind: form.kind, title: form.title.trim(), body: form.body.trim(), event: isEvent ? {
    event_date: form.date.trim(), start_time: form.hour ? `${form.hour.trim()}:00` : null, time_zone: event?.time_zone ?? 'America/Havana', mode: form.mode, venue: optional(form.venue), participation_url: optional(form.url),
    contact: form.contact.trim() ? { kind: form.contactKind, value: form.contact.trim(), label: optional(form.contactLabel) } : null } : null });
}
</script>

<template>
  <form class="long-form" novalidate @submit.prevent="submit"><slot />
    <section><h2>Qué quieres compartir</h2>
      <SelectField v-model="form.kind" label="Tipo" required :options="[{ value: 'news', label: 'Novedad' }, { value: 'event', label: 'Evento' }]" :error="errors.kind" />
      <TextField v-model="form.title" label="Título" required maxlength="200" :error="errors.title" /><TextAreaField v-model="form.body" label="Contenido" :rows="8" required maxlength="10000" :error="errors.body" />
    </section>
    <section v-if="form.kind === 'event'"><h2>Sobre el evento</h2>
      <div class="field-grid"><TextField v-model="form.date" label="Fecha" hint="Año-mes-día, por ejemplo 2027-03-15." required maxlength="10" :error="errors['event.event_date']" /><TextField v-model="form.hour" label="Hora de Cuba" hint="Opcional, por ejemplo 15:30." maxlength="5" :error="errors['event.start_time']" /><SelectField v-model="form.mode" label="Modalidad" :options="eventModes" required /></div>
      <TextField v-model="form.venue" label="Lugar" :required="form.mode !== 'online'" maxlength="5000" :error="errors['event.venue']" /><TextField v-model="form.url" type="url" label="Enlace de participación" hint="Debe empezar por https:// o http://" maxlength="2000" :error="errors['event.participation_url']" />
      <div class="field-grid"><SelectField v-model="form.contactKind" label="Medio de contacto" :options="contactKinds" required /><TextField v-model="form.contact" label="Contacto público" hint="Lo verá cualquier visitante." maxlength="320" :error="errors['event.contact.value'] ?? errors['event.contact']" /><TextField v-model="form.contactLabel" label="Nombre para mostrar" maxlength="80" /></div>
    </section>
    <div class="form-actions"><BaseButton type="submit" :label="action" :loading="busy" loading-label="Guardando…" /></div>
  </form>
</template>
