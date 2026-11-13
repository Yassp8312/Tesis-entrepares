import { ApiClientError } from '../../api/errors.ts';

export type IdentityFlow = 'register' | 'login' | 'confirm-email' | 'request-reset' | 'reset-password' | 'recover-account';
export type IdentityState = 'ready' | 'submitting' | 'accepted' | 'success' | 'error' | 'invalid-link' | 'expired-link' | 'unavailable-link';
export type IdentityField = 'email' | 'password' | 'repeat_password' | 'new_password' | 'claimed_email' | 'reply_contact' | 'statement';
export type IdentityErrors = Partial<Record<IdentityField, string>>;
export interface IdentityValues { email: string; password: string; repeat_password: string; reply_contact: string; statement: string }
export type IdentitySubmission =
  | { flow: 'register' | 'login'; email: string; password: string }
  | { flow: 'request-reset'; email: string }
  | { flow: 'confirm-email' }
  | { flow: 'reset-password'; new_password: string }
  | { flow: 'recover-account'; claimed_email: string; reply_contact: string; statement: string };

export const identityScreens = [
  { path: '/registro', name: 'identity-register', flow: 'register', title: 'Crea tu cuenta', intro: 'El primer paso para encontrar con quién hacer crecer una idea.', action: 'Crear mi cuenta', sending: 'Solicitando el registro…', number: '01' },
  { path: '/entrar', name: 'identity-login', flow: 'login', title: 'Qué bueno encontrarnos.', intro: 'Entra a tu cuenta y sigue construyendo conexiones.', action: 'Entrar a Entrepares', sending: 'Comprobando el acceso…', number: '02' },
  { path: '/confirmar-correo', name: 'identity-confirm-email', flow: 'confirm-email', title: 'Una cuenta. Tu correo.', intro: 'Confirma que tienes acceso al correo que elegiste para Entrepares.', action: 'Confirmar mi correo', sending: 'Confirmando el correo…', number: '03' },
  { path: '/recuperar-acceso', name: 'identity-request-reset', flow: 'request-reset', title: 'Retoma la conversación.', intro: 'Solicita un enlace para elegir una nueva contraseña.', action: 'Solicitar enlace', sending: 'Procesando la solicitud…', number: '04' },
  { path: '/restablecer-contrasena', name: 'identity-reset-password', flow: 'reset-password', title: 'Vuelve a empezar aquí.', intro: 'Elige una nueva contraseña para recuperar el acceso a tu cuenta.', action: 'Guardar nueva contraseña', sending: 'Actualizando la contraseña…', number: '05' },
  { path: '/recuperacion-sin-correo', name: 'identity-recover-account', flow: 'recover-account', title: 'Busquemos otra vía.', intro: 'Solicita una revisión privada si ya no puedes acceder a tu correo.', action: 'Solicitar revisión', sending: 'Procesando la solicitud…', number: '06' },
] as const;

export function screenFor(flow: IdentityFlow) {
  return identityScreens.find(screen => screen.flow === flow)!;
}

export function emptyValues(): IdentityValues {
  return { email: '', password: '', repeat_password: '', reply_contact: '', statement: '' };
}

export function fieldsFor(flow: IdentityFlow): IdentityField[] {
  if (flow === 'confirm-email') return [];
  if (flow === 'reset-password') return ['new_password', 'repeat_password'];
  if (flow === 'recover-account') return ['claimed_email', 'reply_contact', 'statement'];
  return flow === 'request-reset' ? ['email'] : flow === 'login' ? ['email', 'password'] : ['email', 'password', 'repeat_password'];
}

// Solo validación de presentación. La política de contraseña y todas las
// decisiones de identidad pertenecen al servidor, en sus tareas funcionales.
export function validateIdentity(flow: IdentityFlow, values: IdentityValues): IdentityErrors {
  const errors: IdentityErrors = {};
  if (!['confirm-email', 'reset-password'].includes(flow)) {
    const field = flow === 'recover-account' ? 'claimed_email' : 'email';
    const email = values.email.trim();
    if (!email) errors[field] = 'Escribe tu correo electrónico.';
    else if (email.length > 254 || !/^[^\s@]+@[^\s@]+$/.test(email)) errors[field] = 'Revisa el formato del correo electrónico.';
  }
  if (['register', 'login', 'reset-password'].includes(flow)) {
    const field = flow === 'reset-password' ? 'new_password' : 'password';
    if (!values.password.trim()) errors[field] = 'Escribe tu contraseña.';
    else if (values.password.length > 128) errors[field] = 'La contraseña admite hasta 128 caracteres.';
    if (flow !== 'login' && values.password !== values.repeat_password) errors.repeat_password = 'Las contraseñas deben coincidir.';
  }
  if (flow === 'recover-account') {
    if (!values.reply_contact.trim()) errors.reply_contact = 'Indica un nuevo correo al que tengas acceso.';
    else if (values.reply_contact.trim().length > 254 || !/^[^\s@]+@[^\s@]+$/.test(values.reply_contact.trim())) errors.reply_contact = 'Revisa el formato del nuevo correo. Admite hasta 254 caracteres.';
    if (!values.statement.trim()) errors.statement = 'Explica brevemente por qué necesitas recuperar el acceso.';
    else if (values.statement.length > 5000) errors.statement = 'Usa hasta 5000 caracteres para la explicación.';
  }
  return errors;
}

// La repetición es local. Los tokens de enlace los incorporará el coordinador
// funcional; la pantalla no los recoge, muestra, persiste o envía por sí sola.
export function identitySubmission(flow: IdentityFlow, values: IdentityValues): IdentitySubmission {
  switch (flow) {
    case 'confirm-email': return { flow };
    case 'reset-password': return { flow, new_password: values.password };
    case 'request-reset': return { flow, email: values.email.trim() };
    case 'recover-account': return { flow, claimed_email: values.email.trim(), reply_contact: values.reply_contact.trim(), statement: values.statement.trim() };
    default: return { flow, email: values.email.trim(), password: values.password };
  }
}

export function acceptedMessage(flow: IdentityFlow): string {
  if (flow === 'register') return 'Si el registro procede, recibirás indicaciones en tu correo. Si ya tienes una cuenta, puedes entrar o solicitar recuperar el acceso.';
  if (flow === 'recover-account') return 'Si la solicitud procede, recibirás indicaciones por la vía de contacto aportada. La solicitud no acredita por sí sola tu identidad ni cambia el acceso.';
  return 'Si existe una cuenta que pueda usar esta vía, recibirás indicaciones en su correo. Revisa también la carpeta de correo no deseado.';
}

export interface IdentityProblem { title: string; message: string; fields: IdentityErrors }
export function identityProblem(flow: IdentityFlow, error: unknown): IdentityProblem {
  const fallback = { title: 'No pudimos completar la operación', message: 'Inténtalo de nuevo más tarde. Si el resultado no está claro, comprueba el estado antes de repetir la solicitud.', fields: {} };
  if (!(error instanceof ApiClientError)) return fallback;
  if (error.kind !== 'api') return { ...fallback, message: error.message };
  const code = error.problem?.code;
  if (code === 'THROTTLED') return { ...fallback, title: 'Espera un momento', message: 'Has realizado varios intentos. Espera antes de volver a intentarlo.' };
  if (code === 'CSRF_FAILED') return { ...fallback, title: 'Necesitamos renovar la comprobación', message: 'Vuelve a intentarlo. La solicitud no se repetirá automáticamente.' };
  if (code === 'POLICY_NOT_CONFIGURED') return { ...fallback, title: 'Esta vía todavía no está disponible', message: 'Puedes volver a las otras opciones de acceso. No se ha concedido acceso por esta solicitud.' };
  if (flow === 'login' && ['AUTH_REQUIRED', 'FORBIDDEN', 'VALIDATION_ERROR'].includes(code ?? '')) return { ...fallback, title: 'Revisa tus datos de acceso', message: 'No pudimos iniciar sesión con esos datos. Revisa el correo y la contraseña o solicita recuperar el acceso.' };
  if (['confirm-email', 'reset-password'].includes(flow) && ['STATE_CONFLICT', 'NOT_FOUND'].includes(code ?? '')) return { ...fallback, title: 'Este enlace ya no está disponible', message: 'Puede haber caducado, haberse utilizado o haber sido sustituido. No se ha completado la operación con este enlace.' };
  if (code === 'VALIDATION_ERROR') {
    const fields: IdentityErrors = {};
    for (const issue of error.problem?.fields ?? []) {
      const field = issue.path as IdentityField;
      if (fieldsFor(flow).includes(field) && !fields[field]) fields[field] = issue.message;
    }
    return { title: 'Revisa los datos del formulario', message: 'Corrige los campos indicados y vuelve a intentarlo.', fields };
  }
  return fallback;
}
