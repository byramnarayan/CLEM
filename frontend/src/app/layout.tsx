import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { fontClasses } from "@/styles/fonts";
import { Providers } from "./providers";
import "@/styles/tokens.css";
import "@/styles/base.css";

export const metadata: Metadata = {
  title: { default: "CLEM", template: "%s | CLEM" },
  description: "Cash and liquidity exception management",
};
export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    // Browser extensions add attributes to <html> before React loads. This ignores those, on this tag only.
    <html lang="en" className={fontClasses} suppressHydrationWarning>
      <body><Providers>{children}</Providers></body>
    </html>
  );
}
