import type { Metadata } from "next";
import { FeedsPage } from "@/features/facts/components/FeedsPage";

export const metadata: Metadata = { title: "Bank feeds" };

export default function Page() {
  return <FeedsPage />;
}
