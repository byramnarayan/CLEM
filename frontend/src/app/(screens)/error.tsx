"use client";

import { useEffect } from "react";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";

/** A bug on one screen does not take the menu away. The terminal shows the full error. */
export default function ScreenError({ error, reset }: { error: Error; reset: () => void }) {
  useEffect(() => console.error(error), [error]);
  return (
    <Panel title="This screen stopped working">
      <div className="stack">
        <p>Your data is safe. Please try again. If it happens again, tell the team that looks after CLEM.</p>
        <div><Button kind="main" onClick={reset}>Try again</Button></div>
      </div>
    </Panel>
  );
}
