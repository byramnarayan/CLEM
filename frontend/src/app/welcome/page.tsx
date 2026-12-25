import type { Metadata } from "next";
import { WelcomePage } from "@/features/auth/components/WelcomePage";

export const metadata: Metadata = { title: "Choose your password", referrer: "no-referrer" };

/** Outside the folder (screens), because this person cannot sign in yet. */
export default function Page() {
  return <WelcomePage />;
}
