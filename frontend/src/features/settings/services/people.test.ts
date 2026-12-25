import { describe, expect, it } from "vitest";
import type { PersonChange } from "@/api/auth/types";
import { changeWords } from "./people";

const roles = [{ id: "analyst", name: "Operations analyst" }, { id: "admin", name: "Admin" }];
const change = (values: Partial<PersonChange>) => ({ kind: "add", old: null, new: null, ...values }) as PersonChange;

describe("what was asked about a person", () => {
  it("says the role in words, and the email of a new person", () => {
    expect(changeWords(change({ new: { role: "analyst", email: "lena@example.com" } }), roles)).toBe("is new: Operations analyst, lena@example.com");
    expect(changeWords(change({ kind: "role", old: { role: "analyst" }, new: { role: "admin" } }), roles)).toBe("changes from Operations analyst to Admin");
    expect(changeWords(change({ kind: "block" }), roles)).toBe("was blocked");
  });
});
