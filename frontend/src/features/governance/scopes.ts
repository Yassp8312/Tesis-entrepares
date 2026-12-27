import { computed } from 'vue';
import { business } from '../../api/business.ts';
import { scope } from '../../api/contracts.ts';
import type { Scope } from '../../api/contracts.ts';
import { find, scopeKinds } from '../shared/labels.ts';
import { useLoad } from '../shared/loading.ts';
/** Catálogo público de ámbitos; se recorre completo para mostrar nombres y no identificadores. */
export function useScopes() {
  const state = useLoad(async signal => {
    const rows: Scope[] = [];
    for (let page = 1; page <= 20; page++) {
      const result = await business.list('catalog/academic-scopes/', scope, { query: { page, page_size: 100 }, signal });
      rows.push(...result.results);
      if (rows.length >= result.count || !result.results.length) break;
    }
    return rows;
  });
  const rows = computed(() => state.data.value ?? []);
  const options = computed(() => rows.value.map(item => ({ value: item.id, label: `${item.name} · ${find(scopeKinds, item.kind)}` })));
  const nameOf = (id: string | null) => rows.value.find(item => item.id === id)?.name ?? (id ? 'Ámbito académico' : 'Toda la plataforma');
  return { ...state, rows, options, nameOf };
}
