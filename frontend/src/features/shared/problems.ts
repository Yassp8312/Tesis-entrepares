import { ApiClientError } from '../../api/errors.ts';

export interface Notice { title: string; message: string; tone: 'danger' | 'warning' | 'success' | 'info' }
export type FieldErrors = Record<string, string>;

const MESSAGES: Record<string, [string, string]> = {
  AUTH_REQUIRED: ['Tu sesión terminó', 'Vuelve a entrar para continuar.'],
  FORBIDDEN: ['No tienes acceso a esta acción', 'Puede requerir verificación personal, otra función o un contexto distinto.'],
  NOT_FOUND: ['No encontramos este contenido', 'Puede haberse cerrado, retirado o no estar disponible para ti.'],
  STATE_CONFLICT: ['El estado actual no lo permite', 'Alguien pudo resolverlo antes o la acción ya no corresponde. Actualiza y comprueba.'],
  VERSION_CONFLICT: ['Hay una versión más reciente', 'Otra edición se guardó antes que la tuya. Actualiza los datos y vuelve a aplicar tu cambio.'],
  POLICY_NOT_CONFIGURED: ['Esta función todavía no está habilitada', 'Falta definir su procedimiento en esta instalación.'],
  THROTTLED: ['Espera un momento', 'Hiciste muchas solicitudes seguidas. Inténtalo dentro de unos minutos.'],
  CSRF_FAILED: ['Necesitamos renovar la comprobación', 'Vuelve a intentarlo. La operación no se repitió.'],
  VALIDATION_ERROR: ['Revisa los datos', 'Corrige los campos indicados y vuelve a intentarlo.'],
};

export function describe(error: unknown): Notice {
  if (error instanceof ApiClientError) {
    const known = MESSAGES[error.problem?.code ?? ''];
    if (known) return { title: known[0], message: known[1], tone: 'danger' };
    if (error.kind !== 'api') return { title: 'No pudimos completar la operación', message: error.message, tone: 'danger' };
  }
  return { title: 'No pudimos completar la operación', message: 'Inténtalo de nuevo. Si el resultado no está claro, actualiza antes de repetirla.', tone: 'danger' };
}
/** Un mensaje por ruta de campo; los de formulario quedan en la clave «$». */
export function fieldErrors(error: unknown): FieldErrors {
  const result: FieldErrors = {};
  if (error instanceof ApiClientError) for (const issue of error.problem?.fields ?? []) result[issue.path] ??= issue.message;
  return result;
}
export const isCode = (error: unknown, code: string) => error instanceof ApiClientError && error.problem?.code === code;
