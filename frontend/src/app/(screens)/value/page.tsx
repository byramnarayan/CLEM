import { Suspense } from "react";
import type { Metadata } from "next";
import { ValuePage } from "@/features/value/components/ValuePage";

export const metadata: Metadata = { title: "Value" };

export default function Page() {
  return <Suspense><ValuePage /></Suspense>; // an earlier day is in the web address
}
