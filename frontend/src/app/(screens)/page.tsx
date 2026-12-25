import { Suspense } from "react";
import type { Metadata } from "next";
import { ExceptionsPage } from "@/features/cases/components/ExceptionsPage";

export const metadata: Metadata = { title: "Exceptions" };

export default function Page() {
  return <Suspense><ExceptionsPage /></Suspense>; // an earlier day is in the web address
}
