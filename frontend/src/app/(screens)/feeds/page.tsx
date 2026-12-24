import type { Metadata } from "next";
import { FeedsPage } from "@/features/feeds/FeedsPage";

export const metadata: Metadata = { title: "Bank feeds" };

export default function Page() {
  return <FeedsPage />;
}
