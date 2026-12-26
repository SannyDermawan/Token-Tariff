import { type FormEvent, useEffect, useRef, useState } from "react";
import { Icon } from "./icons.tsx";
import recorded from "./replays.json";
import { model, n0 } from "./data.ts";

type Diff = { field: string; asked: unknown; used: unknown };
type Step = { kind: "reader" | "model" | "tool"; ms?: number; tokens?: number | null; error?: string | null; name?: string; args?: string; ok?: boolean; result?: Record<string, unknown> | null; mismatch?: Diff[] };
export type Story = { live: boolean; question: string; model: string; version: "v1" | "v2"; steps: Step[]; reply: string; slip: Record<string, unknown> | null; answer_mismatch: Diff[]; red: boolean; finished: boolean; trace_id: string; tokens: number; ms: number };

const RUNS = recorded as unknown as Story[];
// Ready questions, each one in both languages.
const READY = [
  { label: "Day after tomorrow", en: "I want to visit the Tirtamaya office the day after tomorrow. What's the first open slot?", id: "Lusa saya mau ke kantor Tirtamaya. Slot pertama yang kosong jam berapa?" },
  { label: "3 copies", en: "I need 3 copies of the police clearance certificate. I'm bringing Rp150,000. What's the total and my change?", id: "Saya butuh SKCK 3 rangkap. Saya bawa Rp150.000. Totalnya berapa dan kembaliannya berapa?" },
  { label: "Express", en: "Express small business permit with a capital of Rp120,000,000. If I pay with half a million, how much do I get back?", id: "Izin usaha mikro pakai layanan kilat, modal saya Rp120.000.000. Kalau saya bayar pakai uang setengah juta, kembaliannya berapa?" },
];
const FIELD: Record<string, string> = { service: "Service", office: "Office", copies: "Copies", express: "Express", declared_value: "Value", cash: "Cash", date: "Date", time: "Time", documents: "Documents", total: "Total", language: "Language", lookup: "Lookup" };
const TOOL: Record<string, string> = { calc_fee: "Fee calculator", get_requirements: "Document list", find_slot: "Appointment finder" };
const NOTE: Record<string, string> = {
  quota: "Today's free model quota is used up, so this is a recorded run.", not_ready: "The live agent is not reachable right now, so this is a recorded run.",
  failed: "The live run failed, so this is a recorded run.", busy: "Many people are asking right now, so this is a recorded run.", visitor_limit: "You have used your share of live questions for now, so this is a recorded run.",
};
const nice = (v: unknown): string => typeof v === "boolean" ? (v ? "yes" : "no") : Array.isArray(v) ? v.map(nice).join(", ") : typeof v === "number" ? (v >= 1000 ? `Rp${n0(v)}` : String(v)) : String(v ?? "nothing").replace(/_/g, " ");
const flat = (s?: string): [string, unknown][] => { try { const a = JSON.parse(s || "{}"); return Object.entries({ ...a, ...(a.options ?? {}) }).filter(([k]) => k !== "options"); } catch { return []; } };
const wait = (ms: number) => new Promise((r) => setTimeout(r, matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : ms));

function Found({ diffs }: { diffs: Diff[] }) {
  return <ul className="found">{diffs.map((d) => <li key={d.field}><b>{FIELD[d.field] ?? d.field}</b><span>asked <em>{nice(d.asked)}</em></span><span>got <em>{nice(d.used)}</em></span></li>)}</ul>;
}

const NOTED: [string, string][] = [["service", "service"], ["office", "office"], ["copies", "copies"], ["express", "express"], ["declared_value", "value"], ["cash", "cash"], ["day", "day"], ["from_time", "from"]];

function Line({ s, slip }: { s: Step; slip: Story["slip"] }) {
  const red = !!s.mismatch?.length || !!s.error;
  return (
    <li className={red ? "red" : ""}>
      <span className="ok"><Icon name={red ? "cross" : "check"} /></span>
      <div>
        <p className="what">{s.kind === "tool" ? TOOL[s.name!] ?? s.name : s.kind === "reader" ? "Slip reader" : "Agent thinks"}{!!s.ms && <small>{n0(s.ms)} ms</small>}</p>
        {s.kind === "tool" && <p className="sent">{flat(s.args).map(([k, v]) => <code key={k}>{k.replace(/_/g, " ")} {nice(v)}</code>)}</p>}
        {s.kind === "reader" && <><p className="hint">Notes what you asked for. It never talks to the agent.</p>
          <p className="sent">{NOTED.filter(([k]) => slip?.[k]).map(([k, n]) => <code key={k}>{n} {nice(slip![k])}</code>)}</p></>}
        {s.error && <p className="hint">{s.error}</p>}
        {!!s.mismatch?.length && <Found diffs={s.mismatch} />}
      </div>
    </li>
  );
}

export function Try() {
  const [q, setQ] = useState(READY[0].id), [version, setVersion] = useState<"v1" | "v2">("v1");
  const [run, setRun] = useState<Story | null>(null), [shown, setShown] = useState(0), [busy, setBusy] = useState(false), [note, setNote] = useState("");
  const turn = useRef(0), panel = useRef<HTMLDivElement>(null);
  const means = READY.find((r) => r.id === q)?.en;
  useEffect(() => () => { turn.current = -1; }, []);

  const play = async (r: Story, me: number) => {
    setRun(r);
    for (let i = 1; i <= r.steps.length + 1; i++) {
      await wait(420);
      if (turn.current !== me) return;
      setShown(i);
    }
  };
  const go = async (question: string, v = version) => {
    const me = ++turn.current;
    setBusy(true); setRun(null); setShown(0); setNote("");
    if (innerWidth < 900) panel.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    let why = "failed", r: Story | null = null;
    try {
      const res = await fetch("/api/ask", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ question, version: v }) });
      const body = await res.json();
      if (res.ok) r = body; else why = body.error ?? why;
    } catch { /* offline or blocked: play the recording */ }
    if (turn.current !== me) return;
    if (!r) {
      r = RUNS.find((x) => x.question === question && x.version === v) ?? null;
      setNote(r ? NOTE[why] ?? NOTE.failed : why === "length" ? "Please ask in 3 to 300 characters." : `${(NOTE[why] ?? NOTE.failed).split(", so")[0].split(". This")[0]}. The ready questions have recorded runs.`);
    }
    if (r) await play(r, me);
    if (turn.current === me) setBusy(false);
  };
  const submit = (e: FormEvent) => { e.preventDefault(); if (!busy && q.trim().length > 2) go(q.trim()); };
  const done = !!run && shown > run.steps.length;

  return (
    <section id="try" className="sec try">
      <header className="top"><h2>Ask the <em>agent</em></h2><p>If a tool misses what you asked for, it turns red.</p></header>
      <div className="desk">
        <div className="slip-shadow"><div className="perforated paper"><form className="slip" onSubmit={submit}>
          <h3>Your question</h3>
          <textarea value={q} maxLength={300} rows={4} aria-label="Your question" onChange={(e) => setQ(e.target.value)} />
          {means && <p className="means">{means}</p>}
          <div className="ready" role="group" aria-label="Ready questions">{READY.map((r) => (
            <div key={r.label}><b>{r.label}</b>{(["en", "id"] as const).map((l) => (
              <button type="button" key={l} aria-label={`${r.label}, ${l === "en" ? "English" : "Indonesian"}`} aria-pressed={r[l] === q} onClick={() => setQ(r[l])}>{l === "en" ? "English" : "Indonesian"}</button>))}</div>))}</div>
          <div className="which" role="group" aria-label="Which version of the agent">{(["v1", "v2"] as const).map((v) => (
            <button type="button" key={v} aria-pressed={v === version} onClick={() => setVersion(v)}>{v === "v1" ? "Before the fix" : "After the fix"}</button>))}</div>
          <button className="send" disabled={busy}>{busy ? "Asking…" : "Ask"}</button>
          <small className="privacy">A made-up city office where today is January 5, 2027. Questions are stored in Sentry, so leave out personal details.</small>
        </form></div></div>
        <div className="trace" ref={panel} aria-live="polite">
          <div className="trace-head"><span>{run ? (run.live ? "Live run" : "Recorded run") : "The trace"}</span><span>{run ? `${run.model} · ${run.version === "v1" ? "before the fix" : "after the fix"}` : ""}</span></div>
          {note && <p className="note">{note}</p>}
          {!run && <div className="empty">{busy ? <><i className="pulse" />The agent is working</> : note ? null : "Ask something and every step shows up here."}</div>}
          {run && <ol>{run.steps.slice(0, shown).map((s, i) => <Line key={i} s={s} slip={run.slip} />)}
            {done && <li className={run.answer_mismatch.length || !run.finished ? "red" : ""}>
              <span className="ok"><Icon name={run.answer_mismatch.length || !run.finished ? "cross" : "check"} /></span>
              <div><p className="what">Answer</p><p className="reply">{run.reply.replace(/\*\*/g, "") || "The agent gave up without an answer."}</p>{!!run.answer_mismatch.length && <Found diffs={run.answer_mismatch} />}</div></li>}
          </ol>}
          {done && <p className={run.red ? "verdict bad" : run.slip && run.steps.some((s) => s.kind === "tool") ? "verdict" : "verdict plain"}>{run.red ? !run.live ? "Red with the check. When this run was recorded, Sentry showed no error." : run.steps.some((s) => s.error) ? "Red in Sentry." : "Red in Sentry. Without the check, this run shows no error." : run.slip ? run.steps.some((s) => s.kind === "tool") ? "Green. The tools got what you asked for." : "No tool ran, so there was nothing to compare." : "Not checked. The slip reader gave no usable slip."}</p>}
          {done && <p className="id">{n0(run.tokens)} tokens · Sentry trace {run.trace_id.slice(0, 8)}</p>}
        </div>
      </div>
    </section>
  );
}
