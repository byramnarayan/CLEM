import type { Metadata } from "next";
import { StressPage } from "@/features/stress/components/StressPage";

export const metadata: Metadata = { title: "Stress the day" };

/** The guided demo opens this page with one late receipt: /stress?late=KST-88210 */
export default async function Page({ searchParams }: PageProps<"/stress">) {
  const { late } = await searchParams;
  return <StressPage late={typeof late === "string" ? late : null} />;
}
