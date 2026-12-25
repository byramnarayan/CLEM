import { useDays } from "@/api/days/hooks";
import { useMe } from "@/auth/AuthContext";
import { Button } from "@/components/ui/Button";
import { useAddress } from "@/lib/useAddress";
import "./days.css";

/** The earlier day in the web address. Empty means today. The demo has only one day. */
export function useDay(): string {
  const { params } = useAddress();
  return useMe().live ? params.get("day") ?? "" : "";
}

/** Looking back at an earlier day of a live system. */
export function DayPicker() {
  const { live } = useMe();
  const day = useDay();
  const { set } = useAddress();
  const days = useDays(live).data;
  if (!live || !days?.first) return null;
  return (
    <div className="day-picker">
      <label>Day
        <input type="date" min={days.first} max={days.today} value={day || days.today}
          onChange={(e) => { if (e.target.value) set({ day: e.target.value === days.today ? "" : e.target.value }); }} />
      </label>
      {day && <Button onClick={() => set({ day: "" })}>Back to today</Button>}
    </div>
  );
}
