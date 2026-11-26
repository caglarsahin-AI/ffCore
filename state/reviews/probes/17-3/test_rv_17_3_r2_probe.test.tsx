// @vitest-environment jsdom
// Reviewer probe 17-3 r2 (not on the branch): the users screen's turn-off rule against the API rule.
// E1 a read-only superadmin, an inactive writer and a linked (non-local) row never count as writers.
// E2 two writers: the other one can be turned off, yourself never; one writer left: blocked.
import { describe, expect, it } from "vitest";

import { turnOffBlock } from "@/lib/superadmin-guard";

type U = Parameters<typeof turnOffBlock>[0];
const u = (id: string, over: Partial<U> = {}): U => ({
  id,
  auth_source: "local",
  is_active: true,
  is_superadmin: true,
  superadmin_access: "edit",
  ...over,
} as U);

describe("rv_17_3_r2_turn_off_block", () => {
  it("E1/E2", () => {
    const me = u("me");
    const reader = u("r", { superadmin_access: "read" });
    const inactive = u("i", { is_active: false });
    const plain = u("p", { is_superadmin: false, superadmin_access: null as never });
    const other = u("o");
    const cases: [string, unknown][] = [
      ["me alone, self", turnOffBlock(me, "me", [me, reader, inactive, plain])],
      ["other writer, rows me+other", turnOffBlock(other, "me", [me, other])],
      ["other writer, only writer (me not listed)", turnOffBlock(other, "me", [other, reader])],
      ["reader, me only writer", turnOffBlock(reader, "me", [me, reader])],
      ["plain user", turnOffBlock(plain, "me", [me, plain])],
      ["inactive writer back on", turnOffBlock(inactive, "me", [me, inactive])],
    ];
    console.log(`RV E ${JSON.stringify(cases)}`);
    expect(cases[0][1]).toBe("self");
    expect(cases[1][1]).toBeNull();
    expect(cases[2][1]).toBe("last_edit_superadmin");
    expect(cases[3][1]).toBeNull();
    expect(cases[4][1]).toBeNull();
    expect(cases[5][1]).toBeNull();
  });
});
