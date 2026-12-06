import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { join } from "node:path";

// mkt-ekran: what `make seed-mkt` made (tests/mkt/seed.py; keys and e-mails are fixed there),
// read back by global-setup.ts. Nothing here creates data except the payments upstream's calls.
export const ADMIN = "yonetici@example.com"; // Demo Yönetici, superadmin
export const ASKER = "deniz.ornek@example.com"; // Deniz Örnek, analyst+edit: chat, memory, approver
export const PROJECT_KEY = "demo";

// mkt24: the language of the run, MKT_LOCALE (`tr` default, `en` the English cut). The stack must
// be seeded in the same language (`make seed-mkt` with the same MKT_LOCALE, seed.py content()).
export type MktLocale = "tr" | "en";
export function mktLocale(): MktLocale {
  const value = process.env.MKT_LOCALE || "tr";
  if (value !== "tr" && value !== "en") throw new Error(`MKT_LOCALE=${value}: tr or en`);
  return value;
}
// seed.py MCP key in each language (shown on the agent wizard's Tools tab).
export const PAYMENTS_KEY: Record<MktLocale, string> = { tr: "tedarikci-odemeleri", en: "supplier-payments" };
// seed.py UPSTREAM: http://erp.ornek.local/api, the e2e container's own name (`run --name`).
export const UPSTREAM_PORT = 80;

export type MktData = {
  projectId: string;
  agents: Record<"ik-asistani" | "finans-asistani" | "satin-alma-asistani", string>;
  kbId: string; // ik-politikalari
  serverId: string; // PAYMENTS_KEY (05b)
  toolId: string; // the server added as a tool
};

export function password(): string {
  const value = process.env.MKT_PASSWORD;
  if (!value) throw new Error("MKT_PASSWORD is not set: pass it with `run -e MKT_PASSWORD` (docs/onyuz.md)");
  return value;
}

export function mktData(): MktData {
  const raw = process.env.MKT_DATA;
  if (!raw) throw new Error("MKT_DATA is not set: tests/mkt/global-setup.ts did not run");
  return JSON.parse(raw) as MktData;
}

// The UI text of the run's language, read from the messages file (no text is written in a spec).
const messages = JSON.parse(readFileSync(join(__dirname, `../../messages/${mktLocale()}.json`), "utf-8")) as Record<string, unknown>;
export function uiText(path: string): string {
  const value = path.split(".").reduce<unknown>((node, key) => (node as Record<string, unknown>)?.[key], messages);
  if (typeof value !== "string") throw new Error(`messages/${mktLocale()}.json has no text at ${path}`);
  return value;
}

function backend(): string {
  const base = process.env.FFCORE_BACKEND_URL;
  if (!base) throw new Error("FFCORE_BACKEND_URL is not set (compose e2e service sets it)");
  return base;
}

export async function login(email: string): Promise<string> {
  const response = await fetch(`${backend()}/api/v1/auth/login`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ email, password: password() }),
  });
  if (response.status !== 200) {
    throw new Error(`login ${email} returned ${response.status}: run \`make seed-mkt\` on this stack first (docs/onyuz.md)`);
  }
  return (response.headers.get("set-cookie") ?? "").split(";")[0];
}

export async function api<T>(cookie: string, method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(`${backend()}/api/v1${path}`, {
    method,
    headers: { "content-type": "application/json", cookie },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`${method} ${path} → ${response.status} ${await response.text()}`);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

// The payments upstream for the monitoring screen, served by this container under its fixed
// name (10c-3 practice: platform services are refused as upstreams). GET /api/invoices answers
// a list of fictional invoices; anything else answers 404, which the screenshot run never
// asks for (K-MKT-0005: the monitoring screen shows successful calls only).
export async function startPaymentsUpstream(): Promise<{ hits: string[]; close: () => Promise<void> }> {
  const hits: string[] = [];
  const server = createServer((req, res) => {
    const url = new URL(req.url ?? "/", "http://upstream");
    hits.push(`${req.method} ${url.pathname}`);
    const send = (status: number, body: unknown) => {
      res.writeHead(status, { "content-type": "application/json" });
      res.end(JSON.stringify(body));
    };
    if (req.method === "GET" && url.pathname === "/api/invoices") {
      return send(200, {
        invoices: [
          { fatura_no: "F-2026-0412", alici: "Örnek Lojistik A.Ş.", tutar: 12400, para_birimi: "USD" },
          { fatura_no: "F-2026-0398", alici: "Örnek Temizlik Ltd.", tutar: 3150, para_birimi: "USD" },
        ],
      });
    }
    return send(404, { message: "Bulunamadı" });
  });
  await new Promise<void>((resolve) => server.listen(UPSTREAM_PORT, "0.0.0.0", resolve));
  return { hits, close: () => new Promise<void>((resolve) => server.close(() => resolve())) };
}
