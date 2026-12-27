/** Textos y formatos en español, sin decisiones de permiso. */
import type { ContactKind, Funding, PublicOwner } from '../../api/contracts.ts';
import type { IconName, Tone } from '../../components/types.ts';

type Label = { label: string; tone: Tone };
export const contactKinds: { value: ContactKind; label: string }[] = [
  { value: 'email', label: 'Correo' }, { value: 'phone', label: 'Teléfono' },
  { value: 'whatsapp', label: 'WhatsApp' }, { value: 'telegram', label: 'Telegram' },
];
export const contactLabel = (kind: ContactKind) => contactKinds.find(item => item.value === kind)!.label;
export const contactIcon = (kind: ContactKind): IconName => kind === 'email' ? 'correo' : kind === 'phone' ? 'telefono' : 'externo';
export const conditions = { student: 'Estudiante', graduate: 'Graduado o graduada' } as const;
export const institutionKinds = [
  { value: 'university', label: 'Universidad' }, { value: 'research_center', label: 'Centro de investigación' },
  { value: 'productive', label: 'Sector productivo' }, { value: 'other', label: 'Otra' },
];
export const organizationKinds = [
  { value: 'university', label: 'Universidad' }, { value: 'private', label: 'Entidad privada' },
  { value: 'state_other', label: 'Otra entidad estatal' }, { value: 'other', label: 'Otra' },
];
export const scopeKinds = [
  { value: 'institution', label: 'Institución' }, { value: 'faculty', label: 'Facultad' },
  { value: 'career', label: 'Carrera' }, { value: 'other', label: 'Otro' },
];
export const lifecycles: Record<string, Label> = {
  active: { label: 'Abierta a colaboración', tone: 'success' }, closed: { label: 'Cerrada', tone: 'neutral' }, expired: { label: 'Vencida', tone: 'warning' },
};
export const visibilities: Record<string, Label> = {
  visible: { label: 'Visible', tone: 'neutral' }, hidden: { label: 'Oculta por moderación', tone: 'danger' }, removed: { label: 'Retirada por moderación', tone: 'danger' },
};
export const reviewStates: Record<string, Label> = {
  pending: { label: 'En revisión', tone: 'info' }, approved: { label: 'Aprobada', tone: 'success' }, rejected: { label: 'No aprobada', tone: 'danger' },
  withdrawn: { label: 'Retirada', tone: 'neutral' }, recognized: { label: 'Reconocido', tone: 'success' }, open: { label: 'En revisión', tone: 'info' }, resolved: { label: 'Resuelto', tone: 'neutral' },
};
export const lifecycleEvents: Record<string, string> = { publish: 'Publicada', close: 'Cerrada', extend: 'Extendida un mes', expire: 'Venció', reactivate: 'Reactivada' };
export const eventModes = [{ value: 'in_person', label: 'Presencial' }, { value: 'online', label: 'En línea' }, { value: 'hybrid', label: 'Presencial y en línea' }];
export const coverages = [{ value: 'project', label: 'Para todo el proyecto' }, { value: 'collaboration', label: 'Para la colaboración' }];
export const payments = [{ value: 'one_off', label: 'Pago único' }, { value: 'monthly', label: 'Pago mensual' }, { value: 'other', label: 'Otra modalidad' }];
export const currencies = ['CUP', 'USD', 'EUR', 'MLC'].map(value => ({ value, label: value }));
export const restrictable = [
  { value: 'opportunities.publish', label: 'Publicar oportunidades' }, { value: 'opportunities.update', label: 'Editar oportunidades' },
  { value: 'opportunities.close', label: 'Cerrar oportunidades' }, { value: 'opportunities.extend', label: 'Extender oportunidades' },
  { value: 'opportunities.reactivate', label: 'Reactivar oportunidades' }, { value: 'publications.publish', label: 'Publicar novedades y eventos' },
  { value: 'publications.mutate', label: 'Editar o retirar novedades y eventos' }, { value: 'moderation.report', label: 'Reportar contenido' },
  { value: 'directory.read', label: 'Consultar la bolsa de perfiles' },
];
export const contexts = [{ value: 'both', label: 'A título personal y por organizaciones' }, { value: 'personal', label: 'Solo a título personal' }, { value: 'organization', label: 'Solo por organizaciones' }];
export const find = (options: { value: string; label: string }[], value: string) => options.find(item => item.value === value)?.label ?? value;

const ZONE = 'America/Havana';
export function day(value: string) {
  // Una fecha sin hora no se desplaza por la zona del navegador.
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return new Intl.DateTimeFormat('es', { dateStyle: 'long', timeZone: 'UTC' }).format(new Date(value + 'T00:00:00Z'));
  return new Intl.DateTimeFormat('es', { dateStyle: 'long', timeZone: ZONE }).format(new Date(value));
}
/** El vencimiento es el primer instante posterior al último día incluido. */
export const lastDay = (expiresAt: string) => day(new Date(Date.parse(expiresAt) - 1000).toISOString());
export function amount(funding: Funding) {
  const [whole, cents] = funding.estimated_amount.split('.');
  return `${whole.replace(/\B(?=(\d{3})+$)/g, '\u00a0')}${cents === '00' ? '' : ',' + cents} ${funding.currency_code}`;
}
export const ownerLabel = (owner: PublicOwner) => owner.kind === 'organization' ? owner.name : 'Publicación personal';
export const initials = (name: string) => name.trim().split(/\s+/).slice(0, 2).map(word => word[0]?.toUpperCase() ?? '').join('');
export const summary = (value: string, max = 220) => value.length > max ? value.slice(0, max).replace(/\s+\S*$/, '') + '…' : value;
export const newsIndex = (index: number, page = 1, size = 20) => String((page - 1) * size + index + 1).padStart(2, '0');

export const time = (value: string) => value.slice(0, 5);
export const eventWhen = (event: { event_date: string; start_time: string | null }) => event.start_time ? `${day(event.event_date)}, ${time(event.start_time)}` : day(event.event_date);
export const moment = (value: string) => new Intl.DateTimeFormat('es', { dateStyle: 'medium', timeStyle: 'short', timeZone: ZONE }).format(new Date(value));
export const today = () => new Intl.DateTimeFormat('en-CA', { timeZone: ZONE }).format(new Date());
