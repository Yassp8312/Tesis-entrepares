/** Llamadas de negocio: cada respuesta se valida antes de llegar a una pantalla. */
import { api as defaultClient } from './client.ts';
import type { ApiClient, JsonValue, RequestOptions } from './client.ts';
import { ApiClientError } from './errors.ts';
import { page } from './shape.ts';
import type { Page, Shape } from './shape.ts';

type Query = Record<string, string | number | boolean | undefined>;
export interface ReadOptions { query?: Query; signal?: AbortSignal; organizationId?: string }

export function createBusinessApi(client: ApiClient) {
  async function call<T>(path: string, expected: number, shape: Shape<T>, options: RequestOptions): Promise<T> {
    const result = await client.requestResult(path, options);
    if (result.status !== expected || !shape.check(result.data)) throw new ApiClientError('invalid-response', result.status);
    return result.data;
  }
  const clean = (query?: Query) => query && Object.fromEntries(Object.entries(query).filter(([, value]) => value !== '' && value !== undefined));
  return {
    get: <T>(path: string, shape: Shape<T>, options: ReadOptions = {}) => call(path, 200, shape, { ...options, query: clean(options.query) }),
    list: <T>(path: string, shape: Shape<T>, options: ReadOptions = {}): Promise<Page<T>> => call(path, 200, page(shape), { ...options, query: clean(options.query) }),
    create: <T>(path: string, shape: Shape<T>, body: JsonValue) => call(path, 201, shape, { method: 'POST', body }),
    act: <T>(path: string, shape: Shape<T>, body: JsonValue) => call(path, 200, shape, { method: 'POST', body }),
    put: <T>(path: string, shape: Shape<T>, body: JsonValue) => call(path, 200, shape, { method: 'PUT', body }),
    patch: <T>(path: string, shape: Shape<T>, body: JsonValue) => call(path, 200, shape, { method: 'PATCH', body }),
  };
}
export const business = createBusinessApi(defaultClient);
