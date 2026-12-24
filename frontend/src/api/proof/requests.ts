import { get, post } from "@/api/core/client";
import type { ProofView } from "./types";

export const proofApi = {
  view: () => get<ProofView>("/proof"),
  run: (kind: "forecast" | "agent") => post(`/proof/${kind}/run`),
};
