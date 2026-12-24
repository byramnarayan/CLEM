import type { ReactNode } from "react";
import { AuthGate } from "@/auth/AuthGate";
import { Shell } from "@/components/layout/Shell";

/** Every screen in this folder needs a signed-in person and gets the same frame. */
export default function ScreensLayout({ children }: { children: ReactNode }) {
  return <AuthGate><Shell>{children}</Shell></AuthGate>;
}
