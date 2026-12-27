import { ref, watch } from 'vue';
import type { IdentitySession } from '../identity/session.ts';

/** Contexto de consulta en memoria; nunca vuelve al personal en silencio tras una denegación. */
const selected = ref('');
let watched: IdentitySession | null = null;
export function directoryContext(session: IdentitySession) {
  if (watched !== session) {
    watched = session; selected.value = '';
    watch(() => session.state.privacyEpoch, () => { selected.value = ''; });
  }
  // Sin verificación personal, la única vía posible es una entidad representada.
  const access = session.state.access;
  if (!selected.value && access && !access.personal_verified && access.organization_contexts.length) selected.value = access.organization_contexts[0].organization_id;
  return selected;
}
