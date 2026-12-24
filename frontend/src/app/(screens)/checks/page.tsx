import type { Metadata } from "next";
import { ChecksPage } from "@/features/checks/ChecksPage";

export const metadata: Metadata = { title: "Checks" };

export default function Page() {
  return <ChecksPage />;
}
