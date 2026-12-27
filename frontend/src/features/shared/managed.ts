/** Rutas de gestión personales y de entidad: mismo comportamiento, contexto explícito. */
export function managedPaths(kind: 'opportunities' | 'publications', organizationId?: string) {
  const word = kind === 'opportunities' ? 'oportunidades' : 'novedades';
  return {
    api: organizationId ? `organizations/${organizationId}/${kind}/` : `me/${kind}/`,
    page: organizationId ? `/organizaciones/${organizationId}/${word}` : `/mis-${word}`,
  };
}
