import { describe, expect, it } from "vitest";

import en from "@/messages/en.json";
import tr from "@/messages/tr.json";

// 18-kosu-3, 17 scenario #29: every 17 text is translated. test_10a_8 checks that the keys match;
// this checks the values: a Turkish value equal to the English one is an untranslated text,
// unless it is listed here with the reason it reads the same in both languages.
type Tree = { [key: string]: string | Tree };

const NAMESPACES = ["Login", "LoginCallback", "Password", "Users", "Identity", "Mappings"] as const;
const SAME_IN_BOTH: Record<string, string> = {
  "Identity.testElapsed": "a number and a unit ({ms} ms)",
};

function untranslated(a: Tree, b: Tree, prefix: string): string[] {
  return Object.entries(a).flatMap(([k, v]) => {
    const other = b?.[k];
    if (typeof v === "string") return other === v ? [`${prefix}${k}`] : [];
    return untranslated(v, (other ?? {}) as Tree, `${prefix}${k}.`);
  });
}

describe("test_18_17_29_tr_values", () => {
  it("has a Turkish text for every 17 screen text", () => {
    const found = NAMESPACES.flatMap((ns) =>
      untranslated((en as unknown as Tree)[ns] as Tree, (tr as unknown as Tree)[ns] as Tree, `${ns}.`),
    );
    expect(found.filter((key) => !(key in SAME_IN_BOTH))).toEqual([]);
  });

  it("lists only texts that exist", () => {
    for (const key of Object.keys(SAME_IN_BOTH)) {
      const [ns, ...rest] = key.split(".");
      let node: string | Tree = (en as unknown as Tree)[ns];
      for (const part of rest) node = (node as Tree)[part];
      expect(typeof node, key).toBe("string");
    }
  });
});
