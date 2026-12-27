import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue';
import type { WatchSource } from 'vue';
import type { Page } from '../../api/shape.ts';
import { ApiClientError } from '../../api/errors.ts';
import { useIdentity } from '../identity/context.ts';
import { describe, fieldErrors, isCode } from './problems.ts';
import type { FieldErrors, Notice } from './problems.ts';

/** Lectura cancelable: una respuesta antigua o de otra cuenta nunca reemplaza a la vigente. */
export function useLoad<T>(read: (signal: AbortSignal) => Promise<T>, sources: WatchSource[] = []) {
  const { session } = useIdentity();
  const data = shallowRef<T | null>(null);
  const problem = ref<Notice | null>(null);
  const failure = shallowRef<unknown>(null);
  const loading = ref(true);
  let controller: AbortController | null = null;
  async function reload() {
    controller?.abort();
    const current = controller = new AbortController();
    loading.value = true; problem.value = null; failure.value = null;
    try {
      const result = await read(current.signal);
      if (current === controller) data.value = result;
    } catch (error) {
      if (current !== controller || error instanceof ApiClientError && error.kind === 'aborted') return;
      data.value = null; failure.value = error; problem.value = describe(error);
      if (isCode(error, 'AUTH_REQUIRED')) void session.refresh();
    } finally { if (current === controller) loading.value = false; }
  }
  watch(sources, () => { void reload(); });
  // Al salir o cambiar de cuenta no queda ningún dato privado en memoria.
  watch(() => session.state.privacyEpoch, () => { controller?.abort(); data.value = null; void reload(); });
  onBeforeUnmount(() => { controller?.abort(); controller = null; data.value = null; });
  void reload();
  return { data, problem, failure, loading, reload };
}

export function useList<T>(read: (page: number, signal: AbortSignal) => Promise<Page<T>>, sources: WatchSource[] = []) {
  const page = ref(1);
  const state = useLoad(signal => read(page.value, signal), [page]);
  watch(sources, () => { if (page.value === 1) void state.reload(); else page.value = 1; });
  const pages = computed(() => state.data.value ? Math.max(1, Math.ceil(state.data.value.count / state.data.value.page_size)) : 1);
  return { ...state, page, pages, items: computed(() => state.data.value?.results ?? []) };
}

/** Escritura única: sin reintento automático y con errores asociados a su campo. */
export function useAction() {
  const busy = ref(false);
  const notice = ref<Notice | null>(null);
  const errors = ref<FieldErrors>({});
  async function run<T>(task: () => Promise<T>, success?: Omit<Notice, 'tone'>): Promise<T | undefined> {
    if (busy.value) return undefined;
    busy.value = true; notice.value = null; errors.value = {};
    try {
      const result = await task();
      if (success) notice.value = { ...success, tone: 'success' };
      return result;
    } catch (error) {
      errors.value = fieldErrors(error);
      notice.value = describe(error);
      const general = errors.value.$;
      if (general) notice.value.message = general;
      return undefined;
    } finally { busy.value = false; }
  }
  function clear() { notice.value = null; errors.value = {}; }
  return { busy, notice, errors, run, clear };
}

export const optional = (value: string) => value.trim() || null;
