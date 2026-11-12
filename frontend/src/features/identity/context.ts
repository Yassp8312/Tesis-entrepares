import { inject } from 'vue';
import type { InjectionKey } from 'vue';
import type { IdentitySession } from './session.ts';
import type { PrivateLinks } from './private-links.ts';

export interface IdentityContext { session: IdentitySession; links: PrivateLinks }
export const identityContext: InjectionKey<IdentityContext> = Symbol('Entrepares identity');
export function useIdentity() {
  const context = inject(identityContext);
  if (!context) throw new Error('No se inicializó el contexto de cuenta.');
  return context;
}
