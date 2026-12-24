"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode, useState } from "react";
import { useLiveUpdates } from "@/api/core/useLiveUpdates";
import { DemoClock } from "@/components/demo/DemoClock";
import { DemoDrawer } from "@/components/demo/DemoDrawer";
import { GuidePanel } from "@/components/guide/GuidePanel";
import { UserMenu } from "./UserMenu";
import "./Shell.css";

const PAGES = [
  ["/", "Exceptions"], ["/position", "Cash position"], ["/stress", "Stress the day"], ["/value", "Value"],
  ["/feeds", "Bank feeds"], ["/checks", "Checks"], ["/learning", "Learning"], ["/proof", "Proof"], ["/settings", "Settings"],
];

/** The frame around every page: menu, business clock, person and demo controls. */
export function Shell({ children }: { children: ReactNode }) {
  const here = usePathname();
  const [side, setSide] = useState<"demo" | "guide" | null>(null);
  const toggle = (name: "demo" | "guide") => setSide(side === name ? null : name);
  useLiveUpdates();
  return (
    <div className="shell">
      <header className="top">
        <div className="brand">CLEM <span>Cash and liquidity exceptions</span></div>
        <nav aria-label="Main">
          {PAGES.map(([to, name]) => <Link key={to} href={to} aria-current={here === to ? "page" : undefined}>{name}</Link>)}
        </nav>
        <div className="top-side">
          <button type="button" className="clock" onClick={() => toggle("guide")} aria-expanded={side === "guide"}>Guided demo</button>
          <DemoClock open={side === "demo"} onToggle={() => toggle("demo")} />
          <UserMenu />
        </div>
      </header>
      <div className={`body${side ? " body-demo" : ""}`}>
        <main>{children}</main>
        {side === "demo" && <DemoDrawer onClose={() => setSide(null)} />}
        {/* Hidden, not removed, so the guide remembers its step. */}
        <div className="side-keep" hidden={side !== "guide"}><GuidePanel onClose={() => setSide(null)} /></div>
      </div>
    </div>
  );
}
