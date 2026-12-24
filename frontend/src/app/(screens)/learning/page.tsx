import type { Metadata } from "next";
import { LearningPage } from "@/features/estimates/learning/components/LearningPage";

export const metadata: Metadata = { title: "Learning" };

export default function Page() {
  return <LearningPage />;
}
