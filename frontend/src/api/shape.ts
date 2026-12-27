/** Validación cerrada de proyecciones: un campo ausente o inesperado invalida la respuesta. */
import { isUuid } from './errors.ts';

export interface Shape<T> { check(value: unknown): value is T }
export type Infer<S> = S extends Shape<infer T> ? T : never;
const shape = <T>(check: (value: unknown) => boolean): Shape<T> => ({ check: check as Shape<T>['check'] });

export const text = (max = 10_000) => shape<string>(value => typeof value === 'string' && value.length > 0 && value.length <= max);
export const uuid = shape<string>(isUuid);
export const bool = shape<boolean>(value => typeof value === 'boolean');
export const int = shape<number>(value => Number.isInteger(value));
export const date = shape<string>(value => typeof value === 'string' && value.length <= 40 && !Number.isNaN(Date.parse(value)));
export const choice = <const T extends string>(...values: T[]) => shape<T>(value => (values as unknown[]).includes(value));
export const nullable = <T>(inner: Shape<T>) => shape<T | null>(value => value === null || inner.check(value));
export const list = <T>(inner: Shape<T>, max = 100) => shape<T[]>(value => Array.isArray(value) && value.length <= max && value.every(item => inner.check(item)));
export const either = <A, B>(a: Shape<A>, b: Shape<B>) => shape<A | B>(value => a.check(value) || b.check(value));
export const anyObject = shape<Record<string, unknown>>(value => typeof value === 'object' && value !== null && !Array.isArray(value));

export function object<F extends Record<string, Shape<unknown>>>(fields: F) {
  const keys = Object.keys(fields);
  return shape<{ [K in keyof F]: Infer<F[K]> }>(value => anyObject.check(value)
    && Object.keys(value).length === keys.length
    && keys.every(key => Object.hasOwn(value, key) && fields[key].check(value[key])));
}

export interface Page<T> { count: number; page: number; page_size: number; results: T[] }
export const page = <T>(inner: Shape<T>): Shape<Page<T>> => object({ count: int, page: int, page_size: int, results: list(inner) });
/** Enlaces abiertos desde contenido ajeno: solo los esquemas que emite el servidor. */
export const contactUrl = shape<string>(value => typeof value === 'string' && /^(mailto:|tel:|https:\/\/wa\.me\/|https:\/\/t\.me\/)/.test(value));
export const webUrl = shape<string>(value => typeof value === 'string' && value.length <= 2000 && /^https?:\/\//i.test(value));
