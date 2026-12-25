import { Suspense } from "react";
import type { Metadata } from "next";
import { PositionPage } from "@/features/estimates/components/PositionPage";

export const metadata: Metadata = { title: "Cash position" };

export default function Page() {
  return <Suspense><PositionPage /></Suspense>; // an earlier day is in the web address
}
