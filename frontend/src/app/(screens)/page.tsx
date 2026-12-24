import type { Metadata } from "next";
import { ExceptionsPage } from "@/features/cases/components/ExceptionsPage";

export const metadata: Metadata = { title: "Exceptions" };

export default function Page() {
  return <ExceptionsPage />;
}
