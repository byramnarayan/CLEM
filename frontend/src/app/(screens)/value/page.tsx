import type { Metadata } from "next";
import { ValuePage } from "@/features/value/ValuePage";

export const metadata: Metadata = { title: "Value" };

export default function Page() {
  return <ValuePage />;
}
