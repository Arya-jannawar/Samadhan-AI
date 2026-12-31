import { portalSession } from "../../../packages/ui/portal-session";
import { z } from "zod";
import { QueryClient } from "@tanstack/react-query";
import { profile, token as tokenSchema } from "./contracts";

const base = import.meta.env.VITE_API_BASE_URL || "/api/v1";
const url = new URL(base, location.origin);
if (
  (url.origin !== location.origin && url.protocol !== "https:") ||
  url.search ||
  url.hash
)
  throw new Error("API must use a same-origin path or HTTPS URL");
const prefix =
  url.origin === location.origin
    ? url.pathname.replace(/\/$/, "")
    : `${url.origin}${url.pathname.replace(/\/$/, "")}`;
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
export const session = portalSession<z.infer<typeof profile>>({
  lab: import.meta.env.VITE_DEMO_LOGIN === "true",
  clear: () => cache.clear(),
  cancelled: () => new ApiError(401),
  login: (email, password) => api("/auth/login", tokenSchema, {
    method: "POST", body: { email, password },
  }),
  demo: role => api("/demo/" + role, tokenSchema, { method: "POST" }),
  profile: () => api("/auth/me", profile),
});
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
  const { epoch: start, token: auth } = session.credentials();
  const method = opts.method ?? "GET";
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
  if (opts.file) {
    const name = opts.file.name.toLowerCase();
    const hinted =
      opts.file.type ||
      (name.endsWith(".pdf")
        ? "application/pdf"
        : name.endsWith(".png")
          ? "image/png"
          : name.endsWith(".jpg") || name.endsWith(".jpeg")
            ? "image/jpeg"
            : "");
    headers["Content-Type"] = hinted || "application/octet-stream";
  }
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
    if (start !== session.credentials().epoch) throw new ApiError(401);
    if (!res.ok) {
      if (res.status === 401 && auth) session.logout();
      throw new ApiError(res.status);
    }
    const parsed = schema.safeParse(await (opts.download ? res.blob() : res.json()));
    if (!parsed.success) throw new ApiError(502);
    if (start !== session.credentials().epoch) throw new ApiError(401);
    return parsed.data;
  } catch (e) {
    if (e instanceof ApiError) throw e;
    throw new ApiError(0);
  } finally {
    clearTimeout(timer);
    opts.signal?.removeEventListener("abort", abort);
  }
}
