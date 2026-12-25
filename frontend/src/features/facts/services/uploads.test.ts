import { describe, expect, it } from "vitest";
import { historyWords } from "@/components/ui/DataOrigin";
import { fileWords, needsApproval, rowCount, stateWords } from "./uploads";

describe("the words for a loaded file", () => {
  it("names what the file holds", () => {
    expect(fileWords({ format: "csv past_delays" })).toBe("Past receipts of a bank");
    expect(fileWords({ format: "camt.053" })).toBe("camt.053");
  });

  it("knows which files a senior must approve", () => {
    expect(["accounts", "banks", "aliases", "expected_flows"].map((k) => needsApproval(k as "accounts"))).toEqual([true, true, true, false]);
  });

  it("counts one row and several rows", () => {
    expect([rowCount(1), rowCount(2)]).toEqual(["1 row", "2 rows"]);
    expect(stateWords("dismissed")[0]).toBe("Dismissed");
  });

  it("always says where history comes from", () => {
    expect(historyWords("real", 30)).toBe("real history, 30 cases");
    expect(historyWords("real", 1, "day")).toBe("real history, 1 day");
    expect(historyWords("made-up", 60)).toBe("made-up history");
  });
});
