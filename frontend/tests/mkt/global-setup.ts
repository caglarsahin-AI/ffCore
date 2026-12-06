import { ADMIN, PAYMENTS_KEY, PROJECT_KEY, api, login, mktLocale } from "./data";
import type { MktData } from "./data";

// Reads back the ids of what `make seed-mkt` made; creates nothing. A stack without the seed
// fails here with the next step (fail-loud), never with an empty screenshot.
export default async function globalSetup() {
  const cookie = await login(ADMIN);
  const projects = await api<{ data: { id: string; key: string }[] }>(cookie, "GET", "/projects");
  const project = projects.data.find((p) => p.key === PROJECT_KEY);
  if (!project) throw new Error(`project ${PROJECT_KEY} is missing: run \`make seed-mkt\` first`);
  const p = `/projects/${project.id}`;

  const agents = await api<{ items: { id: string; key: string }[] }>(cookie, "GET", `${p}/agents`);
  const agentId = (key: string) => {
    const id = agents.items.find((a) => a.key === key)?.id;
    if (!id) throw new Error(`agent ${key} is missing: run \`make seed-mkt\` first`);
    return id;
  };
  const kbs = await api<{ data: { id: string; key: string }[] }>(cookie, "GET", `${p}/knowledge-bases`);
  const servers = await api<{ data: { id: string; key: string }[] }>(cookie, "GET", `${p}/mcp-servers`);
  const tools = await api<{ data: { id: string; key: string }[] }>(cookie, "GET", `${p}/tools`);
  const one = (rows: { id: string; key: string }[], key: string, what: string) => {
    const id = rows.find((r) => r.key === key)?.id;
    if (!id) throw new Error(`${what} ${key} is missing: run \`make seed-mkt\` first`);
    return id;
  };

  const data: MktData = {
    projectId: project.id,
    agents: {
      "ik-asistani": agentId("ik-asistani"),
      "finans-asistani": agentId("finans-asistani"),
      "satin-alma-asistani": agentId("satin-alma-asistani"),
    },
    kbId: one(kbs.data, "ik-politikalari", "knowledge base"),
    serverId: one(servers.data, PAYMENTS_KEY[mktLocale()], "MCP server"),
    toolId: one(tools.data, PAYMENTS_KEY[mktLocale()], "tool"),
  };
  process.env.MKT_DATA = JSON.stringify(data);
}
