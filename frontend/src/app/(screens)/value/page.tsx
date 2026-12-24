import type { Metadata } from "next";
import { ValuePage } from "@/features/value/components/ValuePage";

export const metadata: Metadata = { title: "Value" };

export default function Page() {
  return <ValuePage />;
}
