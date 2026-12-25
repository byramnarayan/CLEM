/**
 * File:    src/features/decision/components/card/DecisionCard.tsx
 * Feature: decision
 * Moved:   from src/features/case/card/DecisionCard.tsx. Only the imports changed.
 */
import Link from "next/link";
import { useState } from "react";
import { casesApi } from "@/api/cases/requests";
import type { Card, CaseDetail } from "@/api/cases/types";
import { ChanceBar } from "@/components/charts/ChanceBar";
import { HowCalculated } from "@/components/explain/HowCalculated";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { historyWords } from "@/components/ui/DataOrigin";
import { Dialog } from "@/components/ui/Dialog";
import { Notice } from "@/components/ui/Status";
import { ADVICE_TONE } from "@/components/ui/words";
import { money, percent, time } from "@/lib/format";
import { CardCheck } from "./CardCheck";
import { OptionsTable } from "./OptionsTable";
import { WhatIf } from "./WhatIf";
import "./card.css";

/** The heart of CLEM: what may go wrong, what to do, and by when. */
export function DecisionCard({ data, card }: { data: CaseDetail; card: Card }) {
  const [open, setOpen] = useState<"what-if" | "check" | null>(null);
  const money_ = (v: number) => money(v, data.currency);
  return (
    <section className={`panel card card-${card.advice}`}>
      <div className="card-top deep corners">
        <div className="row between small soft">
          <span>Decision card {card.version}, made at {time(card.made_at)}</span>
          {card.confidence && (
            <Badge tone={card.confidence === "solid" ? ADVICE_TONE.no_action : "amber"}>
              {card.confidence === "solid" ? "Same advice across the likely range" : "Close call: a person should look closely"}
            </Badge>
          )}
        </div>
        <h2 className="card-headline">{card.headline}</h2>
        <p className="card-why">{why(card, money_)}</p>
      </div>

      {card.kind === "funding" && card.chance !== null && card.shortfall > 0 && (
        <div>
          <p><strong>{percent(card.chance)}</strong> chance of a shortfall{card.chance_low !== null && card.chance_high !== null
            && (card.chance_low === 1 ? " (assumed, not measured)" : ` (likely range ${percent(card.chance_low)} to ${percent(card.chance_high)})`)}</p>
          <ChanceBar chance={card.chance} low={card.chance_low ?? card.chance} high={card.chance_high ?? card.chance} breakEven={card.break_even} />
          {card.chance_used !== undefined && card.chance_low !== 1 && (
            <p className="small">The advice uses the careful end of that range, <strong>{percent(card.chance_used)}</strong>, because history is short.</p>
          )}
          <PastCases card={card} />
        </div>
      )}
      {!!card.committed_funding && (
        <p>Approved funding on its way: <strong>{money_(card.committed_funding)}</strong>. Cash that the bank
          confirmed: <strong>{money_(card.balance ?? 0)}</strong>.</p>
      )}
      {card.notes.map((note) => <Notice key={note} tone="amber">{note}</Notice>)}
      {card.options.length > 0 && <OptionsTable card={card} currency={data.currency} />}
      <div className="row">
        {card.kind === "funding" && card.payment && card.shortfall > 0 && (
          <Button onClick={() => setOpen("what-if")}>Try other numbers</Button>
        )}
        {data.account_id !== null && card.kind === "funding" && <Link className="button button-plain" href={`/plans/${data.account_id}`}>Plan for this account</Link>}
        <Button onClick={() => setOpen("check")}>Check this card</Button>
        <a className="button button-plain" href={casesApi.reportUrl(data.id)} download>Download the case report</a>
      </div>
      <HowCalculated notes={card.explain} />
      {open === "what-if" && (
        <Dialog title="Try other numbers" onClose={() => setOpen(null)}><WhatIf id={data.id} card={card} currency={data.currency} /></Dialog>
      )}
      {open === "check" && (
        <Dialog title="Check this card" onClose={() => setOpen(null)}><CardCheck id={data.id} version={card.version} /></Dialog>
      )}
    </section>
  );
}

function why(card: Card, show: (v: number) => string): string {
  if (card.kind === "amount") {
    return "This payment has not been released yet. A hold gives people time to check it.";
  }
  if (!card.payment) return "No payment is waiting on this account.";
  const { reference, amount, due_at, hard_deadline } = card.payment;
  const payment = `the ${show(amount)} payment ${reference} at ${time(due_at)}`;
  if (card.advice === "check_funding") return `There is enough cash for ${payment} only if the approved funding arrives in time.`;
  if (card.shortfall <= 0) return `There is enough cash for ${payment}.`;
  const cause = card.causes.length ? `If ${card.causes.join(" and ")} does not arrive, ` : "If nothing changes, ";
  return `${cause}${payment} will be ${show(card.shortfall)} short. ${hard_deadline ? "This deadline is fixed." : "This payment can be late for a charge."}`;
}

function PastCases({ card }: { card: Card }) {
  const cause = card.receipts.find((r) => card.causes.includes(r.label));
  const fact = card.arrival_facts.find((f) => f.flow_id === cause?.id) ?? card.arrival_facts[0];
  if (!fact || !fact.cases || !card.feed_ok || card.many_late) return null;
  return (
    <p className="small soft">
      Based on {fact.cases} past cases ({fact.based_on}{fact.history && fact.history_cases !== undefined && `, ${historyWords(fact.history, fact.history_cases)}`}) that were still missing after {fact.waited} minutes.{" "}
      {fact.cases - fact.arrived} of them did not arrive in time.
    </p>
  );
}
