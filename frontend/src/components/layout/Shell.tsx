import { useState } from "react";
import { NavLink, Outlet } from "react-router";
import { useLiveUpdates } from "@/api/hooks";
import { DemoClock } from "@/components/demo/DemoClock";
import { DemoDrawer } from "@/components/demo/DemoDrawer";
import { UserMenu } from "./UserMenu";
import "./Shell.css";

const PAGES = [
  ["/", "Exceptions"], ["/position", "Cash position"], ["/value", "Value"], ["/feeds", "Bank feeds"], ["/learning", "Learning"],
  ["/settings", "Settings"],
];

/** The frame around every page: menu, business clock, person and demo controls. */
export function Shell() {
  const [demoOpen, setDemoOpen] = useState(false);
  useLiveUpdates();
  return (
    <div className="shell">
      <header className="top">
        <div className="brand">CLEM <span>Cash and liquidity exceptions</span></div>
        <nav aria-label="Main">
          {PAGES.map(([to, name]) => <NavLink key={to} to={to} end={to === "/"}>{name}</NavLink>)}
        </nav>
        <div className="top-side">
          <DemoClock open={demoOpen} onToggle={() => setDemoOpen(!demoOpen)} />
          <UserMenu />
        </div>
      </header>
      <div className={`body${demoOpen ? " body-demo" : ""}`}>
        <main><Outlet /></main>
        {demoOpen && <DemoDrawer onClose={() => setDemoOpen(false)} />}
      </div>
    </div>
  );
}
