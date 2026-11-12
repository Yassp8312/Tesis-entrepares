import { reactive, readonly } from 'vue';
import { ApiClientError } from '../../api/errors.ts';
import { identityProblem } from './presentation.ts';
import type { IdentityFlow, IdentityProblem, IdentityState, IdentitySubmission } from './presentation.ts';
import type { IdentitySession } from './session.ts';
import type { PrivateLinks } from './private-links.ts';

export function createIdentityJourney(flow: IdentityFlow, session: IdentitySession, links: PrivateLinks) {
  const state = reactive<{ phase: IdentityState; problem?: IdentityProblem }>({ phase: 'ready' });
  let disposed = false;
  function edit() { if (state.phase === 'error') { state.phase = 'ready'; state.problem = undefined; } }
  async function submit(input: IdentitySubmission) {
    if (disposed || input.flow !== flow || ['submitting', 'accepted', 'success'].includes(state.phase)) return;
    const token = links.read(flow);
    const revision = links.revision.value;
    const linked = flow === 'confirm-email' || flow === 'reset-password';
    if (linked && !token) { state.phase = 'unavailable-link'; return; }
    state.phase = 'submitting'; state.problem = undefined;
    try {
      switch (input.flow) {
        case 'register': await session.service.register(input.email, input.password); break;
        case 'login': await session.login(input.email, input.password); break;
        case 'request-reset': await session.service.requestReset(input.email); break;
        case 'recover-account': await session.service.recover(input.claimed_email, input.reply_contact, input.statement); break;
        case 'confirm-email': await session.service.confirm(token!); break;
        case 'reset-password': await session.service.reset(token!, input.new_password); break;
      }
      const current = !disposed && (!linked || revision === links.revision.value);
      // Una operación confirmada puede afectar a la sesión incluso tras navegar.
      if (flow === 'reset-password') { session.invalidate(); void session.refresh(); }
      if (flow === 'confirm-email') void session.refresh();
      if (!current) { if (!disposed) state.phase = 'ready'; return; }
      if (linked) links.clear();
      state.phase = ['register', 'request-reset', 'recover-account'].includes(flow) ? 'accepted' : 'success';
    } catch (error) {
      if (disposed) return;
      if (linked && revision !== links.revision.value) { state.phase = 'ready'; return; }
      state.problem = identityProblem(flow, error);
      if (linked && error instanceof ApiClientError && ['STATE_CONFLICT', 'NOT_FOUND'].includes(error.problem?.code ?? '')) {
        links.clear(); state.phase = 'unavailable-link';
      } else state.phase = 'error';
    }
  }
  return { state: readonly(state), submit, edit, dispose: () => { disposed = true; } };
}
