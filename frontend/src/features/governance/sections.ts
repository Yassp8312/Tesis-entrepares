/** Orientación de interfaz: el servidor vuelve a decidir cada operación. */
export const sections = [
  { slug: 'verificaciones', title: 'Verificaciones personales', text: 'Revisa el respaldo de estudiantes y graduados de tu ámbito.', capabilities: ['academics.verification.review'] },
  { slug: 'investigadores', title: 'Distinción de investigador', text: 'Propón, resuelve o concede la distinción en tu ámbito.', capabilities: ['academics.researcher.request', 'academics.researcher.award'] },
  { slug: 'delegaciones', title: 'Delegaciones', text: 'Autoriza a otras personas y retira esas autorizaciones.', capabilities: ['academics.verification.review', 'academics.researcher.request', 'academics.researcher.award', 'publications.highlight'] },
  { slug: 'ambitos', title: 'Ámbitos académicos', text: 'Mantén la estructura de facultades y carreras.', capabilities: ['academics.scope.manage'] },
  { slug: 'dominios', title: 'Dominios institucionales', text: 'Reconoce los correos que acreditan pertenencia.', capabilities: ['academics.domain.manage'] },
  { slug: 'organizaciones', title: 'Organizaciones', text: 'Revisa las solicitudes de entidades.', capabilities: ['organizations.verification.review'] },
  { slug: 'reportes', title: 'Reportes de contenido', text: 'Decide sobre reportes y aplica medidas.', capabilities: ['moderation.review'] },
  { slug: 'ocultos', title: 'Contenido oculto', text: 'Vuelve a mostrar lo que se ocultó por error.', capabilities: ['moderation.review'] },
  { slug: 'revisiones', title: 'Revisión de medidas', text: 'Atiende a quien no está de acuerdo con una medida.', capabilities: ['moderation.review'] },
  { slug: 'destacados', title: 'Destacados', text: 'Consulta y retira contenido destacado.', capabilities: ['publications.highlight'] },
  { slug: 'recuperaciones', title: 'Recuperación de cuentas', text: 'Atiende a quien perdió el acceso a su correo.', capabilities: ['identity.recovery.review'] },
  { slug: 'historial', title: 'Historial de decisiones', text: 'Consulta quién decidió, qué y cuándo.', capabilities: ['audit.read'] },
] as const;
export type SectionSlug = typeof sections[number]['slug'];
