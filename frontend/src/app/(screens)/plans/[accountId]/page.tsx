import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PlanPage } from "@/features/decision/components/planner/PlanPage";

export const metadata: Metadata = { title: "Account plan" };

export default async function Page({ params }: PageProps<"/plans/[accountId]">) {
  const { accountId } = await params;
  if (!/^\d+$/.test(accountId)) notFound();
  return <PlanPage key={accountId} account={Number(accountId)} />;
}
