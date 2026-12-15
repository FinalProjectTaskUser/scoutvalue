import type {
  CompareResponse,
  Explanation,
  Health,
  Meta,
  Page,
  PlayerDetail,
  PlayerInput,
  PlayerQuery,
  PlayerSummary,
  PredictResponse,
  SimilarPlayer,
  UndervaluedQuery,
} from "./types";

export const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "/api/v1";
export const USE_MOCKS = import.meta.env.VITE_USE_MOCKS === "1" || import.meta.env.VITE_USE_MOCKS === "true";

export type FieldErrors = Record<string, string>;

export class ApiError extends Error {
  kind: "network" | "http";
  status: number;
  fieldErrors: FieldErrors;
  constructor(kind: "network" | "http", status: number, message: string, fieldErrors: FieldErrors = {}) {
    super(message);
    this.kind = kind;
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

/**
 * Parse error bodies. Supports the backend's format
 *   {"detail": "<Georgian text>", "errors": [{"field","message","type"}]}
 * as well as FastAPI's default {"detail": "text"} / {"detail": [{loc, msg, type}]}.
 */
export function parseErrorBody(status: number, body: unknown): ApiError {
  const fieldErrors: FieldErrors = {};
  let message = status === 404 ? "ჩანაწერი ვერ მოიძებნა" : `სერვერის შეცდომა (${status})`;
  const b = (body ?? {}) as { detail?: unknown; errors?: unknown };
  const detail = b.detail;
  if (Array.isArray(b.errors)) {
    for (const e of b.errors as { field?: string; message?: string }[]) {
      const f = e.field || "_form";
      if (e.message && !fieldErrors[f]) fieldErrors[f] = e.message;
    }
  }
  if (typeof detail === "string") {
    message = detail;
  } else if (Array.isArray(detail)) {
    const msgs: string[] = [];
    for (const d of detail as { loc?: (string | number)[]; msg?: string }[]) {
      const loc = (d.loc ?? []).filter((x) => x !== "body");
      const field = String(loc[loc.length - 1] ?? "") || "_form";
      const msg = (d.msg ?? "").replace(/^Value error,\s*/i, "");
      if (!fieldErrors[field]) fieldErrors[field] = msg;
      msgs.push(msg);
    }
    message = msgs.join("; ");
  }
  return new ApiError("http", status, message, fieldErrors);
}

function qs(params: object): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

type MockRouter = (method: string, path: string, body?: unknown) => Promise<{ status: number; body: unknown }>;
let mockRouter: Promise<MockRouter> | null = null;

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  if (USE_MOCKS) {
    mockRouter ??= import("../mocks/router").then((m) => m.mockRoute);
    const route = await mockRouter;
    const res = await route(method, path, body);
    if (res.status >= 400) throw parseErrorBody(res.status, res.body);
    return res.body as T;
  }
  let res: Response;
  try {
    res = await fetch(API_BASE + path, {
      method,
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("network", 0, "სერვერთან კავშირი ვერ დამყარდა");
  }
  // Vite proxy returns 502/504 (or 500 with empty body) when the backend is down.
  const text = await res.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!res.ok) {
    if ((res.status === 502 || res.status === 503 || res.status === 504 || res.status === 500) && data === null) {
      throw new ApiError("network", res.status, "სერვერთან კავშირი ვერ დამყარდა");
    }
    throw parseErrorBody(res.status, data);
  }
  return data as T;
}

export const api = {
  health: () => request<Health>("GET", "/health"),
  meta: () => request<Meta>("GET", "/meta"),
  players: (q: PlayerQuery) => request<Page<PlayerSummary>>("GET", `/players${qs(q)}`),
  player: (id: number | string) => request<PlayerDetail>("GET", `/players/${id}`),
  explain: (id: number | string) => request<Explanation>("GET", `/players/${id}/explain`),
  similar: (id: number | string, k = 5) => request<SimilarPlayer[]>("GET", `/players/${id}/similar${qs({ k })}`),
  compare: (a: number, b: number) => request<CompareResponse>("GET", `/compare${qs({ ids: `${a},${b}` })}`),
  undervalued: (q: UndervaluedQuery) => request<PlayerSummary[]>("GET", `/undervalued${qs(q)}`),
  predict: (input: PlayerInput) => request<PredictResponse>("POST", "/predict", input),
};
