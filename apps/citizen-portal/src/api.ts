import { z } from "zod";
import { QueryClient } from "@tanstack/react-query";
import { profile, token as tokenSchema } from "./contracts";

const base = import.meta.env.VITE_API_BASE_URL || "/api/v1";
const url = new URL(base, location.origin);
if (url.origin !== location.origin || url.search || url.hash)
  throw new Error("API must use a same-origin path");
const prefix = url.pathname.replace(/\/$/, "");
export class ApiError extends Error {
  constructor(public readonly status: number) {
    super("Request unavailable");
  }
}
export const cache = new QueryClient({
  defaultOptions: {
    queries: { retry: false, refetchOnWindowFocus: false, staleTime: 0 },
    mutations: { retry: false },
  },
});
type Account = z.infer<typeof profile>;
let secret = "",
  account: Account | null = null,
  expiry: ReturnType<typeof setTimeout> | undefined,
  epoch = 0;
const listeners = new Set<() => void>();
export const session = {
  get: () => account,
  subscribe: (f: () => void) => {
    listeners.add(f);
    return () => {
      listeners.delete(f);
    };
  },
  logout() {
    epoch++;
    secret = "";
    account = null;
    clearTimeout(expiry);
    cache.clear();
    listeners.forEach((f) => f());
  },
  async login(email: string, password: string) {
    this.logout();
    const before = epoch;
    const data = await api("/auth/login", tokenSchema, {
      method: "POST",
      body: { email, password },
    });
    if (epoch !== before) throw new ApiError(401);
    secret = data.access_token;
    expiry = setTimeout(
      () => this.logout(),
      Math.min(data.expires_in * 1000, 2147483647),
    );
    try {
      const me = await api("/auth/me", profile);
      if (epoch !== before) throw new ApiError(401);
      account = me;
      listeners.forEach((f) => f());
    } catch (e) {
      if (epoch === before) this.logout();
      throw e;
    }
  },
};
type Options = {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  signal?: AbortSignal;
  approvedAudio?: Blob;
  file?: File;
  download?: boolean;
  headers?: Record<string, string>;
};
export async function api<T>(
  path: string,
  schema: z.ZodType<T>,
  opts: Options = {},
): Promise<T> {
  const start = epoch,
    auth = secret,
    method = opts.method ?? "GET";
  const headers: Record<string, string> = {
    Accept: "application/json",
    "X-Correlation-ID": crypto.randomUUID(),
  };
  if (auth) headers.Authorization = "Bearer " + auth;
  if (opts.approvedAudio) {
    headers["Content-Type"] = "audio/wav";
    headers["X-Audio-Consent"] = "explicit";
  }
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (opts.file) headers["Content-Type"] = opts.file.type;
  if (opts.headers) Object.assign(headers, opts.headers);
  const controller = new AbortController(),
    abort = () => controller.abort();
  const timer = setTimeout(abort, path.startsWith("/local-model-pilot/") ? 215000 : 15000);
  opts.signal?.addEventListener("abort", abort, { once: true });
  if (opts.signal?.aborted) abort();
  try {
    const res = await fetch(prefix + path, {
      method,
      body:
        opts.file ?? opts.approvedAudio ??
        (opts.body === undefined ? undefined : JSON.stringify(opts.body)),
      headers,
      signal: controller.signal,
      cache: "no-store",
      credentials: "omit",
      redirect: "error",
    });
    if (start !== epoch) throw new ApiError(401);
    if (!res.ok) {
      if (res.status === 401 && auth) session.logout();
      throw new ApiError(res.status);
    }
    const parsed = schema.safeParse(await (opts.download ? res.blob() : res.json()));
    if (!parsed.success) throw new ApiError(502);
    if (start !== epoch) throw new ApiError(401);
    return parsed.data;
  } catch (e) {
    if (e instanceof ApiError) throw e;
    throw new ApiError(0);
  } finally {
    clearTimeout(timer);
    opts.signal?.removeEventListener("abort", abort);
  }
}
