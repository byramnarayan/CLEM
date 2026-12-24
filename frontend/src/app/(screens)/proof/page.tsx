import type { Metadata } from "next";
import { ProofPage } from "@/features/proof/ProofPage";

export const metadata: Metadata = { title: "Proof" };

export default function Page() {
  return <ProofPage />;
}
