import { type KeyboardEvent, type ReactNode, useId, useState } from "react";
import "./ui.css";

export interface Tab { id: string; name: string; /** A few words when something in this tab waits for a person. */ alert?: string; content: ReactNode }

/** Shows one part at a time. The other parts stay on the page, hidden, so typed text is not lost. */
export function Tabs({ label, tabs, chosen: given, onChoose }: {
  label: string; tabs: Tab[]; /** Only when the page keeps the open tab itself, for example in the web address. */ chosen?: string; onChoose?: (id: string) => void;
}) {
  const base = useId();
  const [own, setOwn] = useState(tabs[0]?.id);
  const chosen = given ?? own;
  const setChosen = onChoose ?? setOwn;
  const open = tabs.some((t) => t.id === chosen) ? chosen : tabs[0]?.id;

  function move(event: KeyboardEvent) {
    const at = tabs.findIndex((t) => t.id === open);
    const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: tabs.length - 1 }[event.key];
    if (to === undefined) return;
    event.preventDefault();
    const next = tabs[(to + tabs.length) % tabs.length];
    setChosen(next.id);
    document.getElementById(`${base}-${next.id}`)?.focus();
  }

  return (
    <section className="panel tabs">
      <div className="tab-list" role="tablist" aria-label={label} onKeyDown={move}>
        {tabs.map((t) => (
          <button key={t.id} type="button" role="tab" id={`${base}-${t.id}`} aria-controls={`${base}-${t.id}-part`} aria-selected={t.id === open}
            tabIndex={t.id === open ? 0 : -1} onClick={() => setChosen(t.id)}>
            {t.name}{t.alert && <span className="tab-alert">{t.alert}</span>}
          </button>
        ))}
      </div>
      {tabs.map((t) => (
        <div key={t.id} role="tabpanel" id={`${base}-${t.id}-part`} aria-labelledby={`${base}-${t.id}`} hidden={t.id !== open}>{t.content}</div>
      ))}
    </section>
  );
}
