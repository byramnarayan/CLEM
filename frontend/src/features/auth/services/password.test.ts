import { describe, expect, it } from "vitest";
import { passwordProblem } from "./password";

describe("a new password", () => {
  it("is long enough and typed twice in the same way", () => {
    expect(passwordProblem("short", "short")).toMatch(/12 characters/);
    expect(passwordProblem("river stone maple", "river stone mapel")).toMatch(/not the same/);
    expect(passwordProblem("river stone maple", "river stone maple")).toBeNull();
  });
});
