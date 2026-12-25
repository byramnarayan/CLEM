import { type ReactNode, useEffect, useRef } from "react";
import { Button } from "./Button";
import "./ui.css";

export function Dialog({ title, onClose, side = false, children }: { title: string; onClose: () => void; /** A tall panel at the right. */ side?: boolean; children: ReactNode }) {
  const box = useRef<HTMLDialogElement>(null);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    box.current?.showModal();
    return () => { mounted.current = false; };
  }, []);

  /** Tells the page after the closing motion. A page that already removed this dialog is not told again. */
  async function closed() {
    await Promise.allSettled((box.current?.getAnimations({ subtree: true }) ?? []).map((a) => a.finished));
    if (mounted.current) onClose();
  }
  return (
    <dialog ref={box} className={side ? "dialog dialog-side" : "dialog"} onClose={closed} aria-label={title}>
      <header className="panel-head">
        <h2>{title}</h2>
        <Button kind="link" onClick={() => box.current?.close()} aria-label="Close">Close</Button>
      </header>
      {children}
    </dialog>
  );
}
