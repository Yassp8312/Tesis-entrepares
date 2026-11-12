import { isCsrfToken } from '../../api/client.ts';
import type { ApiClient, ApiResult, JsonValue } from '../../api/client.ts';
import { ApiClientError, isUuid } from '../../api/errors.ts';

export interface AccountSelf { id: string; email: string; email_confirmed: boolean; personal_verified: boolean }
export interface SessionState { account: AccountSelf; csrf_token: string }
export interface OrganizationContext { organization_id: string; name: string; representation_id: string; capabilities: string[] }
export interface AccessState { personal_verified: boolean; personal_capabilities: string[]; organization_contexts: OrganizationContext[]; restriction_summary: string[] }
export interface ConfirmationResult { email_confirmed: true; personal_verified: boolean; automatic_verification_applied: boolean }

function object(value: unknown): value is Record<string, unknown> { return typeof value === 'object' && value !== null && !Array.isArray(value); }
function exact(value: unknown, keys: string[]): value is Record<string, unknown> {
  return object(value) && Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key));
}
function text(value: unknown, max: number): value is string { return typeof value === 'string' && value.length > 0 && value.length <= max && /\S/.test(value); }
function texts(value: unknown, max: number): value is string[] { return Array.isArray(value) && value.length <= 100 && value.every(item => text(item, max)); }
export function isAccount(value: unknown): value is AccountSelf {
  return exact(value, ['id', 'email', 'email_confirmed', 'personal_verified']) && isUuid(value.id)
    && text(value.email, 254) && /^[^\s@]+@[^\s@]+$/.test(value.email)
    && typeof value.email_confirmed === 'boolean' && typeof value.personal_verified === 'boolean';
}
export function isAccess(value: unknown): value is AccessState {
  return exact(value, ['personal_verified', 'personal_capabilities', 'organization_contexts', 'restriction_summary'])
    && typeof value.personal_verified === 'boolean' && texts(value.personal_capabilities, 80) && texts(value.restriction_summary, 1000)
    && Array.isArray(value.organization_contexts) && value.organization_contexts.length <= 100
    && value.organization_contexts.every(row => exact(row, ['organization_id', 'name', 'representation_id', 'capabilities'])
      && isUuid(row.organization_id) && isUuid(row.representation_id) && text(row.name, 200) && texts(row.capabilities, 80));
}
function checked<T>(result: ApiResult, status: number, valid: (value: unknown) => value is T): T {
  if (result.status !== status || !valid(result.data)) throw new ApiClientError('invalid-response', result.status);
  return result.data;
}
function message(result: ApiResult) {
  checked(result, 202, (value): value is { message: string } => exact(value, ['message']) && text(value.message, 1000));
}
function empty(result: ApiResult) { checked(result, 204, (value): value is undefined => value === undefined); }

export function createIdentityService(client: ApiClient) {
  const post = (path: string, body?: JsonValue, signal?: AbortSignal) => client.requestResult(path, { method: 'POST', body, signal });
  return {
    account: async (signal?: AbortSignal) => checked(await client.requestResult('me/', { signal }), 200, isAccount),
    access: async (signal?: AbortSignal) => checked(await client.requestResult('me/access/', { signal }), 200, isAccess),
    register: async (email: string, password: string) => message(await post('auth/register/', { email, password })),
    login: async (email: string, password: string) => checked(await post('auth/login/', { email, password }), 200,
      (value): value is SessionState => exact(value, ['account', 'csrf_token']) && isAccount(value.account) && isCsrfToken(value.csrf_token)),
    logout: async () => empty(await post('auth/logout/')),
    requestConfirmation: async () => message(await post('me/email-confirmations/')),
    confirm: async (token: string) => checked(await post('auth/email-confirmations/consume/', { token }), 200,
      (value): value is ConfirmationResult => exact(value, ['email_confirmed', 'personal_verified', 'automatic_verification_applied'])
        && value.email_confirmed === true && typeof value.personal_verified === 'boolean' && typeof value.automatic_verification_applied === 'boolean'),
    requestReset: async (email: string) => message(await post('auth/password-resets/', { email })),
    reset: async (token: string, new_password: string) => empty(await post('auth/password-resets/consume/', { token, new_password })),
    recover: async (claimed_email: string, reply_contact: string, statement: string) => message(await post('auth/recovery-requests/', { claimed_email, reply_contact, statement })),
  };
}
export type IdentityService = ReturnType<typeof createIdentityService>;
