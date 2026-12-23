import { type ReactNode, useEffect, useRef } from "react";
import { Button } from "./Button";
import "./ui.css";

export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    box.current?.showModal();
  }, []);
  return (
    <dialog ref={box} className="dialog" onClose={onClose} aria-label={title}>
      <header className="panel-head">
        <h2>{title}</h2>
        <Button kind="link" onClick={onClose} aria-label="Close">Close</Button>
      </header>
      {children}
    </dialog>
  );
}
