import type { Metadata } from "next";
import { Suspense } from "react";
import { FeedsPage } from "@/features/facts/components/FeedsPage";

export const metadata: Metadata = { title: "Bank feeds" };

export default function Page() {
  return <Suspense><FeedsPage /></Suspense>; // the filters are in the web address, which the server does not know
}
