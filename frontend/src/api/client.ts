import { useCallback, useEffect, useState, useSyncExternalStore } from 'react';
import { endpoints } from './generated/endpoints';
import type { operations } from './generated/schema';

export type Operation = keyof typeof endpoints;
type SuccessData<T> = T extends { content: { 'application/json': { data: infer D } } } ? D : never;
export type Result<K extends Operation> = SuccessData<
  operations[K]['responses'][Extract<keyof operations[K]['responses'], 200 | 201>]
>;
export type Options = {
  path?: Record<string, string | number>;
  query?: Record<string, unknown>;
  body?: object | FormData;
};
const authKey = 'seichi_access_token';
export const getToken = () => localStorage.getItem(authKey) || '';
export function setToken(token: string) {
  if (token) localStorage.setItem(authKey, token);
  else localStorage.removeItem(authKey);
  window.dispatchEvent(new Event('seichi-session'));
}
function subscribe(fn: () => void) {
  window.addEventListener('storage', fn);
  window.addEventListener('seichi-session', fn);
  return () => {
    window.removeEventListener('storage', fn);
    window.removeEventListener('seichi-session', fn);
  };
}
export const useToken = () => useSyncExternalStore(subscribe, getToken);
export function notify(message: string, kind: 'success' | 'error' = 'success') {
  window.dispatchEvent(new CustomEvent('seichi-toast', { detail: { message, kind } }));
}
export class ApiError extends Error {
  constructor(
    public code: number,
    message: string,
    public data: any = null,
  ) {
    super(message);
  }
}
async function request(id: Operation, options: Options, signal?: AbortSignal) {
  const [method, template] = endpoints[id];
  const path = template.replace(/\{(\w+)\}/g, (_match, key: string) => {
    const val = options.path?.[key];
    if (val == null) throw new Error('缺少路径参数 ' + key);
    return encodeURIComponent(String(val));
  });
  const query = new URLSearchParams();
  for (const [key, val] of Object.entries(options.query || {})) {
    if (val !== undefined && val !== null && val !== '') query.set(key, String(val));
  }
  const headers = new Headers();
  const token = getToken();
  if (token) headers.set('Authorization', 'Bearer ' + token);
  const multipart = options.body instanceof FormData;
  if (options.body && !multipart) headers.set('Content-Type', 'application/json');
  let response: Response;
  try {
    response = await fetch(path + (query.size ? '?' + query : ''), {
      method,
      headers,
      signal,
      body: multipart
        ? (options.body as FormData)
        : options.body
          ? JSON.stringify(options.body)
          : undefined,
    });
  } catch (e) {
    if (signal?.aborted) throw e;
    const error = new ApiError(0, '无法连接服务，请检查本地后端。');
    notify(error.message, 'error');
    throw error;
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    const error = new ApiError(
      payload.code ?? response.status,
      payload.message || '请求失败，请重试。',
      payload.data,
    );
    if (error.code === 40100 && id !== 'login' && token === getToken()) setToken('');
    notify(String(error.code) + ' · ' + error.message, 'error');
    throw error;
  }
  return response;
}
export function call<K extends Operation>(
  id: K,
  options?: Options,
  signal?: AbortSignal,
): Promise<Result<K>>;
export function call<T>(id: Operation, options?: Options, signal?: AbortSignal): Promise<T>;
export async function call(id: Operation, options: Options = {}, signal?: AbortSignal) {
  const json = await (await request(id, options, signal)).json();
  return json.data;
}
export async function download(id: Operation, options: Options = {}) {
  const res = await request(id, options);
  const disposition = res.headers.get('Content-Disposition') || '';
  const encoded = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
  const filename = encoded
    ? decodeURIComponent(encoded)
    : disposition.match(/filename="?([^";]+)"?/i)?.[1] || 'download';
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
type DataState<T> = {
  data: T | undefined;
  loading: boolean;
  error: Error | null;
  reload: () => void;
};
export function useData<K extends Operation>(
  id: K,
  options?: Options,
  enabled?: boolean,
): DataState<Result<K>>;
export function useData<T>(id: Operation, options?: Options, enabled?: boolean): DataState<T>;
export function useData<T>(id: Operation, options: Options = {}, enabled = true): DataState<T> {
  const token = useToken();
  const [revision, setRevision] = useState(0);
  const key = JSON.stringify([id, options, token]);
  const [state, setState] = useState<{
    key: string;
    data?: T;
    error: Error | null;
    loading: boolean;
  }>({ key: '', error: null, loading: true });
  useEffect(() => {
    if (!enabled) return;
    const abort = new AbortController();
    setState((previous) => ({
      key,
      data: previous.key === key ? previous.data : undefined,
      error: null,
      loading: true,
    }));
    call<T>(id, options, abort.signal)
      .then((data) => {
        if (!abort.signal.aborted) setState({ key, data, error: null, loading: false });
      })
      .catch((error) => {
        if (!abort.signal.aborted) setState({ key, error, loading: false });
      });
    return () => abort.abort();
  }, [key, enabled, revision]);
  const reload = useCallback(() => setRevision((v) => v + 1), []);
  return {
    data: enabled && state.key === key ? state.data : undefined,
    error: enabled && state.key === key ? state.error : null,
    loading: enabled && (state.key !== key || state.loading),
    reload,
  };
}
