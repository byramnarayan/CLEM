import type { Metadata } from "next";
import { ChecksPage } from "@/features/checks/components/ChecksPage";

export const metadata: Metadata = { title: "Checks" };

export default function Page() {
  return <ChecksPage />;
}
