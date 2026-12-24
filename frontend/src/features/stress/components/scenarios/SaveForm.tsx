/**
 * File:    src/features/stress/components/scenarios/SaveForm.tsx
 * Feature: stress
 * Moved:   from src/features/stress/scenarios/SaveForm.tsx. Only the imports changed.
 */
import { type FormEvent, useState } from "react";
import { useSend } from "@/api/core/useSend";
import { stressApi } from "@/api/stress/requests";
import type { Problems, Scenario, StressView } from "@/api/stress/types";
import { Button } from "@/components/ui/Button";
import { Problem } from "@/components/ui/Status";
import { problemWords } from "../../services/words";

interface Props { problems: Problems; changing: Scenario | null; view: StressView; onSaved: () => void }

/** A change is saved as a new version. The old version stays readable. */
export function SaveForm({ problems, changing, view, onSaved }: Props) {
  const [name, setName] = useState(changing?.name ?? "");
  const [reason, setReason] = useState("");
  const [review, setReview] = useState("");
  const send = useSend(onSaved);
  function save(event: FormEvent) {
    event.preventDefault();
    const body = { name, reason, review_on: review, problems };
    send.mutate(() => (changing ? stressApi.saveVersion(changing.number, changing.version, body) : stressApi.save(body)));
  }
  return (
    <form className="stack" onSubmit={save}>
      <p className="small soft">Problems: {problemWords(problems, view)}.</p>
      <label>Name<input type="text" value={name} onChange={(e) => setName(e.target.value)} required minLength={3} maxLength={80} /></label>
      <label>{changing ? "Why do you change it?" : "Why is this worth testing?"}<textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)} required minLength={3} maxLength={400} /></label>
      <label>Look at it again on<input type="date" value={review} onChange={(e) => setReview(e.target.value)} required /></label>
      <Problem error={send.error} />
      <div><Button type="submit" kind="main" disabled={send.isPending}>{send.isPending ? "Saving…" : changing ? `Save version ${changing.version + 1}` : "Save"}</Button></div>
    </form>
  );
}
