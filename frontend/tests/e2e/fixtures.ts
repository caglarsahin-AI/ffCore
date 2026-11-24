// Test accounts for the e2e stack (docker compose -p 10ab --env-file .env.test). Not secrets:
// dummy values in the same style as .env.test, valid only on a throwaway local stack.
export const PASSWORD = "dummy-not-secret-e2e-pw";

// Created once per stack with the CLI (docs/onyuz.md "Acceptance tests"); everything else is made
// through the API by global-setup.ts with a fresh suffix per run, so runs never collide.
export const SUPERADMIN = { email: "e2e-admin@example.org", fullName: "E2E Admin" };

export type Account = { email: string; id: string };
export type Fixture = {
  run: string;
  superadmin: Account;
  reader: Account; // superadmin with access "read"
  projectAdmin: Account; // admin+edit on alpha, admin+read on beta, not a superadmin
  analyst: Account; // analyst+edit on alpha
  analystReader: Account; // analyst+read on alpha (10c-1 r2: a project member in read mode)
  stale: Account; // admin+edit on alpha; set to read during a test (kabul 5)
  lonely: Account; // no membership
  memberCandidate: Account; // not a member anywhere, added in the members test
  expiring: Account; // admin+edit on alpha; its session is revoked during a test (401 path)
  memoryUser: Account; // 14-2: admin+edit on memory only (the screenshots spec)
  alpha: { id: string; key: string };
  beta: { id: string; key: string };
  memory: { id: string; key: string }; // 14-2: memory on; analyst, analystReader, projectAdmin
  // 17-3: the fake OIDC provider's group (fake_oidc.DEFAULT_USER) maps to this project as
  // user/read, so its identity lands in the chat only.
  oidc: { id: string; key: string };
  identityTarget: Account; // 17-3: linked to OIDC, taken back, turned off and on in the users spec
  mustChange: Account & { temporaryPassword: string }; // 17-3: imported, never changes its password
};

// 17-3: the fake OIDC provider's fixed identity and group (backend/tests/fakes/fake_oidc.py).
export const OIDC_USER = { email: "oidc-user@example.test", group: "ffcore-chat" };

export function fixture(): Fixture {
  const raw = process.env.E2E_FIXTURE;
  if (!raw) throw new Error("E2E_FIXTURE is not set: global-setup.ts did not run");
  return JSON.parse(raw) as Fixture;
}
