<script setup lang="ts">
import BrandIcon from '../../components/BrandIcon.vue';
import type { VisibleContact } from '../../api/contracts.ts';
import { contactIcon, contactLabel } from './labels.ts';
defineProps<{ contacts: VisibleContact[] }>();
const external = (url: string) => url.startsWith('https:');
</script>

<template>
  <ul class="contact-links">
    <li v-for="contact in contacts" :key="contact.external_url">
      <a :href="contact.external_url" :target="external(contact.external_url) ? '_blank' : undefined" rel="noopener noreferrer">
        <BrandIcon :name="contactIcon(contact.kind)" /><span><strong>{{ contact.label ?? contactLabel(contact.kind) }}</strong><small>{{ contact.value }}</small></span>
      </a>
    </li>
  </ul>
</template>
