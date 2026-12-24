import { useDemo } from "@/api/demo/hooks";
import { time } from "@/lib/format";
import "./demo.css";

export function DemoClock({ open, onToggle }: { open: boolean; onToggle: () => void }) {
  const demo = useDemo();
  return (
    <button type="button" className="clock" onClick={onToggle} aria-expanded={open}>
      <span className={`clock-light${demo.data?.running ? " clock-on" : ""}`} aria-hidden />
      <strong>{demo.data ? time(demo.data.now) : "--:--"}</strong>
      <span>{open ? "Hide demo controls" : "Demo controls"}</span>
    </button>
  );
}
