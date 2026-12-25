import type { Metadata } from "next";
import { Suspense } from "react";
import { SettingsPage } from "@/features/settings/components/SettingsPage";

export const metadata: Metadata = { title: "Settings" };

export default function Page() {
  return <Suspense><SettingsPage /></Suspense>; // the open part is in the web address
}
