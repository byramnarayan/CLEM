import { useDays } from "@/api/days/hooks";
import { date, time } from "@/lib/format";
import "./days.css";

/** The real date and time of a live system. Nobody can move it. */
export function LiveClock() {
  const days = useDays(true).data;
  return <span className="live-clock"><strong>{days ? time(days.now) : "--:--"}</strong><span className="small soft">{days && date(days.today)}</span></span>;
}

export function OffNotice() {
  const off = useDays(true).data?.off;
  return off ? <p className="notice notice-amber off-notice" role="status">{offWords(off)}</p> : null;
}

export const offWords = (off: { from: string; to: string }) =>
  `CLEM was off from ${date(off.from)}, ${time(off.from)}, to ${date(off.to)}, ${time(off.to)}. It went through this time step by step. What was due then is marked "Found late".`;
