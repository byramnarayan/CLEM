import type { Metadata } from "next";
import { PositionPage } from "@/features/estimates/components/PositionPage";

export const metadata: Metadata = { title: "Cash position" };

export default function Page() {
  return <PositionPage />;
}
