import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { CasePage } from "@/features/cases/components/CasePage";

export async function generateMetadata({ params }: PageProps<"/cases/[id]">): Promise<Metadata> {
  return { title: `Case ${(await params).id}` };
}

export default async function Page({ params }: PageProps<"/cases/[id]">) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();
  return <CasePage id={Number(id)} />;
}
