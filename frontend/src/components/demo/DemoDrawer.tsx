import { useSend } from "@/api/core/useSend";
import { useDemo } from "@/api/demo/hooks";
import { demoApi } from "@/api/demo/requests";
import { Button } from "@/components/ui/Button";
import { Loaded, Problem } from "@/components/ui/Status";
import { time } from "@/lib/format";
import "./demo.css";

const SPEEDS = [1, 5, 15];

/** Moves business time and changes what the simulated bank does. Made-up data only. */
export function DemoDrawer({ onClose }: { onClose: () => void }) {
  const demo = useDemo();
  const send = useSend();
  const go = (request: () => Promise<unknown>) => send.mutate(request);
  return (
    <aside className="drawer" aria-label="Demo controls">
      <Loaded query={demo}>
        {(d) => (
          <div className="stack">
            <div className="row between">
              <h2>Demo controls</h2>
              <Button kind="link" onClick={onClose}>Close</Button>
            </div>
            <p className="small soft">All banks and amounts are made up. The day runs on its own clock.</p>
            <div className="big-clock">{time(d.now)}</div>
            <div className="row">
              <Button disabled={send.isPending} onClick={() => go(() => demoApi.jump({ minutes: 1 }))}>+1 min</Button>
              <Button disabled={send.isPending} onClick={() => go(() => demoApi.jump({ minutes: 5 }))}>+5 min</Button>
              <Button disabled={send.isPending} onClick={() => go(() => demoApi.jump({ minutes: 15 }))}>+15 min</Button>
            </div>
            <div>
              <h3>Jump to</h3>
              <div className="row">
                {d.shortcuts.map((t) => (
                  <Button key={t} disabled={send.isPending || t <= time(d.now)} onClick={() => go(() => demoApi.jump({ to: t }))}>{t}</Button>
                ))}
              </div>
            </div>
            <div>
              <h3>Let the clock run</h3>
              <div className="row">
                {SPEEDS.map((s) => (
                  <Button key={s} kind={d.running && d.speed === s ? "main" : "plain"} disabled={send.isPending}
                    onClick={() => go(() => demoApi.run({ running: true, speed: s }))}>{s}×</Button>
                ))}
                <Button disabled={!d.running || send.isPending} onClick={() => go(() => demoApi.run({ running: false }))}>Pause</Button>
              </div>
            </div>
            <Problem error={send.error} />
            <p className="small soft" role="status">{send.isPending ? "CLEM is working…" : " "}</p>
            <div>
              <h3>Make something happen</h3>
              <ul className="demo-list">
                {d.buttons.map((b) => {
                  const off = (b.name === "restore_feed" && d.broken_feeds.length === 0) || (b.name === "break_feed" && d.broken_feeds.length > 0);
                  return (
                    <li key={b.name}>
                      <button type="button" disabled={off || send.isPending} onClick={() => go(() => demoApi.play(b.name))}>
                        <strong>{b.label}</strong>
                        <span>{b.help}</span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
            {d.can_reset ? (
              <>
                <Button kind="danger" disabled={send.isPending} onClick={() => go(demoApi.reset)}>Start the day again</Button>
                <p className="small soft">This clears today's cases. Reviews and trained models are kept.</p>
              </>
            ) : <p className="small soft">"Start the day again" works only in demo mode.</p>}
          </div>
        )}
      </Loaded>
    </aside>
  );
}
