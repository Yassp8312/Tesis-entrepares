import { reactive, readonly } from 'vue';
import type { ApiClient } from '../../api/client.ts';
import { ApiClientError } from '../../api/errors.ts';
import { createIdentityService } from './service.ts';
import type { AccountSelf, AccessState } from './service.ts';

type Status = 'unknown' | 'checking' | 'authenticated' | 'anonymous' | 'unavailable' | 'closing';
export function createIdentitySession(client: ApiClient, onClear: () => void = () => {}) {
  const service = createIdentityService(client);
  const state = reactive<{ status: Status; account: AccountSelf | null; access: AccessState | null; accessUnavailable: boolean; busy: boolean; logoutUncertain: boolean; privacyEpoch: number }>({
    status: 'unknown', account: null, access: null, accessUnavailable: false, busy: false, logoutUncertain: false, privacyEpoch: 0,
  });
  let generation = 0;
  let reader: AbortController | null = null;
  let flight: Promise<void> | null = null;
  function clear(status: Status, notify = true) {
    generation++; reader?.abort(); reader = null; flight = null;
    state.account = null; state.access = null; state.accessUnavailable = false; state.status = status;
    client.resetCsrf();
    if (notify) { state.privacyEpoch++; onClear(); }
  }
  function invalidate() { clear('unknown'); }
  function unauthenticated(error: unknown) {
    return error instanceof ApiClientError && error.kind === 'api' && ['AUTH_REQUIRED', 'CREDENTIALS_INVALID'].includes(error.problem?.code ?? '');
  }
  async function access(ticket: number, signal?: AbortSignal) {
    try {
      const facts = await service.access(signal);
      if (ticket === generation) { state.access = facts; state.accessUnavailable = false; }
    } catch (error) {
      if (ticket !== generation) return;
      if (unauthenticated(error)) clear('anonymous');
      else { state.access = null; state.accessUnavailable = true; }
    }
  }
  function refresh(): Promise<void> {
    if (state.busy) return Promise.resolve();
    if (flight) return flight;
    const previous = state.account?.id;
    generation++; const ticket = generation;
    reader?.abort(); reader = new AbortController(); const signal = reader.signal;
    state.status = 'checking'; state.account = null; state.access = null; state.accessUnavailable = false;
    const task = (async () => {
      try {
        const account = await service.account(signal);
        if (ticket !== generation) return;
        if (previous !== undefined && previous !== account.id) { state.privacyEpoch++; onClear(); client.resetCsrf(); }
        state.account = account; state.status = 'authenticated'; state.logoutUncertain = false;
        await access(ticket, signal);
      } catch (error) {
        if (ticket === generation) clear(unauthenticated(error) ? 'anonymous' : 'unavailable', previous !== undefined);
      }
    })().finally(() => { if (flight === task) flight = null; });
    flight = task;
    return task;
  }
  async function login(email: string, password: string) {
    if (state.busy) throw new ApiClientError('csrf-reset');
    state.busy = true; clear('checking', false); const ticket = generation;
    try {
      const result = await service.login(email, password);
      if (ticket !== generation) throw new ApiClientError('csrf-reset');
      client.setCsrfToken(result.csrf_token);
      state.account = result.account; state.status = 'authenticated'; state.logoutUncertain = false;
      state.privacyEpoch++; onClear();
      void access(ticket);
    } catch (error) {
      if (ticket === generation) clear('unavailable', false);
      throw error;
    } finally { state.busy = false; }
  }
  async function logout() {
    if (state.busy) throw new ApiClientError('csrf-reset');
    state.busy = true; clear('closing'); const ticket = generation;
    try {
      await service.logout();
      if (ticket === generation) { state.status = 'anonymous'; state.logoutUncertain = false; }
    } catch (error) {
      if (ticket === generation) { state.status = 'unavailable'; state.logoutUncertain = true; }
      throw error;
    } finally { client.resetCsrf(); state.busy = false; }
  }
  return { state: readonly(state), service, refresh, login, logout, invalidate };
}
export type IdentitySession = ReturnType<typeof createIdentitySession>;
