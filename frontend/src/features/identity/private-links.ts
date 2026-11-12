import { readonly, ref } from 'vue';

type LinkFlow = 'confirm-email' | 'reset-password';
export function linkFlow(path: string): LinkFlow | null {
  const normalized = path.replace(/\/+$/, '').toLowerCase();
  if (normalized === '/confirmar-correo') return 'confirm-email';
  return ['/nueva-contrasena', '/restablecer-contrasena'].includes(normalized) ? 'reset-password' : null;
}
export function createPrivateLinks() {
  let current: { flow: LinkFlow; token: string } | null = null;
  const revision = ref(0);
  function clear() { current = null; revision.value++; }
  function capture(path: string, hash: string) {
    clear();
    const flow = linkFlow(path);
    if (!flow || hash.length > 36864) return;
    const parts = new URLSearchParams(hash.replace(/^#/, ''));
    const token = parts.get('token');
    if ([...parts.keys()].length !== 1 || !token || token.length > 4096 || !token.trim() || /[\r\n\t\0]/.test(token)) return;
    current = { flow, token };
  }
  function read(flow: string): string | null { return current?.flow === flow ? current.token : null; }
  function navigate(path: string) { if (current && linkFlow(path) !== current.flow) clear(); }
  // Ejecutar ANTES de crear el historial del router o iniciar consultas de sesión.
  function scrubInitial(location: Pick<Location, 'pathname' | 'search' | 'hash'>, history: Pick<History, 'state' | 'replaceState'>) {
    if (!linkFlow(location.pathname)) return;
    const hasFragment = location.hash && location.hash !== '#contenido';
    if (!hasFragment && !location.search) return;
    if (hasFragment) capture(location.pathname, location.hash);
    try { history.replaceState(history.state, '', location.pathname + (location.hash === '#contenido' ? '#contenido' : '')); }
    catch { clear(); } // Si no pudo retirarse de la URL, no se conserva para enviar.
  }
  return { revision: readonly(revision), capture, read, clear, navigate, scrubInitial };
}
export type PrivateLinks = ReturnType<typeof createPrivateLinks>;
