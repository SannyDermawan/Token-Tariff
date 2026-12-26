import { useCallback, useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { file, LINKS } from "./links.ts";
import { Icon } from "./icons.tsx";
import { Scratch } from "./Scratch.tsx";
import { useFit } from "./useFit.ts";
import { blind, check, redProof, type Compare, type QuietSide, type Version, model, n0, prompt, proof, screens, sec, signed, summary, v1, v1Done, v2, verify } from "./data.ts";

const planned = summary.tasks * summary.plan.models.length * summary.plan.repeats;

function Section({ id, title, line, children, soft }: { id: string; title: ReactNode; line?: ReactNode; children: ReactNode; soft?: boolean }) {
  return (
    <section id={id} className={soft ? "sec soft" : "sec"}>
      <header className="top"><h2>{title}</h2>{line && <p>{line}</p>}</header>
      {children}
    </section>
  );
}
const Waiting = ({ children }: { children: ReactNode }) => <p className="waiting">{children}</p>;
const More = ({ label, children }: { label: string; children: ReactNode }) => <details className="more"><summary>{label}</summary>{children}</details>;

/** Adds "in" once the element is on screen, so its picture draws itself when it is seen. */
function useSeen<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  useEffect(() => {
    const o = new IntersectionObserver(([e]) => { if (e.isIntersecting) { e.target.classList.add("in"); o.disconnect(); } }, { threshold: 0.25 });
    if (ref.current) o.observe(ref.current);
    return () => o.disconnect();
  }, []);
  return ref;
}

// ---------------------------------------------------------------- the bill
function Dots({ marks, total = marks.length }: { marks: boolean[]; total?: number }) {
  const bad = marks.filter((ok) => !ok).length, all = [...Array(bad).fill("bad"), ...Array(marks.length - bad).fill("good"), ...Array(Math.max(0, total - marks.length)).fill("todo")];
  return <div className="dots" aria-hidden="true">{all.map((k, i) => <i key={i} className={k} style={{ "--i": i } as CSSProperties} />)}</div>;
}
function Row({ name, wrong, runs, marks, total }: { name: string; wrong: number; runs: number; marks: boolean[]; total?: number }) {
  return (
    <div className="row">
      <h3>{name}</h3>
      <Dots marks={marks} total={total} />
      <p><strong>{wrong}</strong> of {runs} wrong</p>
    </div>
  );
}
function Pair({ label, en, id, show, hint }: { label: string; en: number; id: number; show: (x: number) => string; hint: string }) {
  const top = Math.max(en, id) || 1;
  return (
    <div className="pair">
      <h3>{label}</h3>
      <div className="vs"><span>English</span><i style={{ "--w": en / top } as CSSProperties} /><b>{show(en)}</b></div>
      <div className="vs id"><span>Indonesian</span><i style={{ "--w": id / top } as CSSProperties} /><b>{show(id)}</b></div>
      <p>{hint}</p>
    </div>
  );
}

function verdict(c: Compare) {
  const ci = c.tariff.tokens_pct_ci95, same = !!ci && ci[0] < 0 && ci[1] > 0, x = c.en.wrong ? c.id.wrong / c.en.wrong : 0;
  const a = same ? "Same tokens." : (c.tariff.tokens_pct ?? 0) > 0 ? "More tokens." : "Fewer tokens.";
  if (c.en.wrong !== c.id.wrong && (c.tariff.sign_test_p ?? 1) > 0.05) return `${a} ${x > 1 ? "A few more" : "A few less"} mistakes, which could be chance.`;
  return `${a} ${x >= 2 ? "Twice the mistakes." : x > 1.15 ? "More mistakes." : x < 0.85 ? "Fewer mistakes." : "Same mistakes."}`;
}

function Results() {
  const ref = useSeen<HTMLDivElement>();
  if (!v1) return <Section id="results" title={<>The <em>bill</em></>}><Waiting>No bill yet. Numbers appear here after they are measured.</Waiting></Section>;
  const { en, id, tariff, pairs } = v1.overall, g = v1.grid ?? [];
  const rows: [string, Compare | null][] = [["All models", v1.overall], ...Object.entries(v1.by_model).map(([m, c]) => [model(m), c] as [string, Compare | null])];
  return (
    <Section id="results" title={<>The <em>bill</em></>} line={verdict(v1.overall)}>
      <div className="walls" ref={ref}>
        <Row name="English" wrong={en.wrong} runs={en.runs} marks={g.map((x) => x[2])} />
        <Row name="Indonesian" wrong={id.wrong} runs={id.runs} marks={g.map((x) => x[3])} />
        <p className="key"><i className="bad" /> wrong answer <i className="good" /> right answer {!v1Done && <em>Preliminary: {pairs} of {planned} pairs</em>}</p>
      </div>
      <div className="pairs">
        <Pair label="Tokens" en={en.tokens_per_run} id={id.tokens_per_run} show={n0} hint={`${signed(tariff.tokens_pct)} per conversation`} />
        <Pair label="Waiting time" en={en.median_model_latency_s} id={id.median_model_latency_s} show={sec} hint="Typical model time" />
        <Pair label="Wrong, with no error" en={en.silent_wrong} id={id.silent_wrong} show={String} hint="Every step said OK" />
      </div>
      <More label="Numbers by model">
        <div className="scroller"><table>
          <thead><tr><th>Model</th><th>Language</th><th>Runs</th><th>Tokens / run</th><th>Model time</th><th>Tool calls failed</th><th>Wrong</th><th>No error shown</th><th>Est. cost / 1,000 runs</th></tr></thead>
          <tbody>{rows.flatMap(([name, c]) => c ? (["en", "id"] as const).map((l) => (
            <tr key={name + l} className={l}>
              {l === "en" && <th rowSpan={2}>{name}</th>}
              <td>{l === "en" ? "English" : "Indonesian"}</td><td>{c[l].runs}</td><td>{n0(c[l].tokens_per_run)}</td><td>{sec(c[l].median_model_latency_s)}</td>
              <td>{c[l].tool_failures} / {c[l].tool_calls}</td><td>{c[l].wrong}</td><td>{c[l].silent_wrong} of {c[l].wrong}</td><td>${c[l].est_cost_usd_per_1000_runs.toFixed(2)}</td>
            </tr>)) : [])}</tbody>
        </table></div>
        {tariff.tokens_pct_ci95 && <p className="fine">Token difference: 95% of resampled task sets fall between {signed(tariff.tokens_pct_ci95[0])} and {signed(tariff.tokens_pct_ci95[1])}. In {tariff.only_id_wrong} pairs only the Indonesian side was wrong, in {tariff.only_en_wrong} only the English side.</p>}
      </More>
    </Section>
  );
}

// ---------------------------------------------------------------- receipts: one real pair
type Quiet = NonNullable<Version["quiet_mistake"]>;
const SERVICE: Record<string, string> = { police_record: "Police certificate", passport_renewal: "Passport renewal", passport_lost: "Lost passport", driving_license_new: "Driving license", business_permit: "Business permit",
  birth_certificate: "Birth certificate", vehicle_tax: "Vehicle tax", health_insurance_registration: "Health insurance" };
const flat = (a: Record<string, unknown> = {}): Record<string, unknown> => Object.fromEntries(Object.entries(a).flatMap(([k, v]) => v && typeof v === "object" ? Object.entries(flat(v as Record<string, unknown>)) : [[k, v]]));
const rp = (x: unknown) => `Rp${n0(Number(x))}`;
const nice = (s: unknown) => String(s).replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

function Slip({ s, other, lang, wrong, ask }: { s: QuietSide; other: QuietSide; lang: string; wrong: boolean; ask: string }) {
  const a = flat(s.call[0]?.args), b = flat(other.call[0]?.args), res = s.result ?? {};
  const lines: [string, string, boolean][] = [];
  for (const k of new Set([...Object.keys(a), ...Object.keys(b)])) {
    if (k === "service") continue;
    const v = a[k], off = String(v ?? "") !== String(b[k] ?? "");
    const val = k === "copies" ? `× ${v ?? 1}` : k === "express" ? (v ? "yes" : "no") : ["cash", "declared_value"].includes(k) ? rp(v) : v === undefined ? "none" : nice(v);
    lines.push([k === "cash" ? "Cash" : nice(k), val, wrong && off]);
  }
  return (
    <div className="slip">
      <p className="from">Asked in {lang}{lang !== "English" && ", shown here in English"}</p>
      <q>{ask}</q>
      <hr />
      <h3>{SERVICE[String(a.service)] ?? nice(a.service ?? a.office ?? "City office")}</h3>
      <dl>{lines.map(([k, v, off]) => <div key={k} className={off ? "off" : ""}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      <hr />
      <dl className="sum">
        {"total_idr" in res && !!res.total_idr && <div className={wrong ? "off" : ""}><dt>Total</dt><dd>{rp(res.total_idr)}</dd></div>}
        {"change_idr" in res && !!res.total_idr && <div className={wrong ? "off" : ""}><dt>Change</dt><dd>{rp(res.change_idr)}</dd></div>}
        {!!res.date && !res.total_idr && <div className={wrong ? "off" : ""}><dt>Date</dt><dd>{String(res.date)}</dd></div>}
        {!!res.time && !res.total_idr && <div className={wrong ? "off" : ""}><dt>Time</dt><dd>{String(res.time)}</dd></div>}
      </dl>
      <span className={wrong ? "seal bad" : "seal"}>{wrong ? "Wrong" : "Correct"}</span>
    </div>
  );
}

function Receipts() {
  const paint = useCallback((c: CanvasRenderingContext2D, w: number, h: number) => {
    c.globalCompositeOperation = "source-over";
    c.fillStyle = "#D6000A";
    c.fillRect(0, 0, w, h);
    c.textAlign = "center";
    c.fillStyle = "rgba(0,0,0,.22)";
    c.font = `400 ${w * 0.5}px "Instrument Serif", serif`;
    c.fillText("?", w / 2, h * 0.52);
    c.fillStyle = "#fff";
    c.font = '700 20px "Inter Variable", sans-serif';
    c.fillText("Scratch: same question,", w / 2, h * 0.68);
    c.fillText("asked in Indonesian", w / 2, h * 0.68 + 27);
  }, []);
  const m = v1?.quiet_mistake as Quiet | undefined | null;
  const ask = m?.en.question.at(-1) ?? "";
  return (
    <Section id="receipts" soft title={<>Two <em>receipts</em></>} line={m ? "One question. Two languages. Two prices." : undefined}>
      {!m ? <Waiting>The two receipts print after the first real pair has run.</Waiting> : (
        <>
          <div className="slips">
            <div className="slip-shadow"><div className="perforated paper"><Slip s={m.en} other={m.id} lang="English" wrong={false} ask={ask} /></div></div>
            <div className="slip-shadow tilt"><div className="perforated paper"><Scratch paint={paint} brush={44} label="Scratch to see the receipt for the same question in Indonesian"><Slip s={m.id} other={m.en} lang="Indonesian" wrong ask={ask} /></Scratch></div></div>
          </div>
          <p className="after-slips">Real run, task {m.task_id}. {m.models.map(model).join(" and ")} made the same mistake.</p>
        </>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- traces
function Waterfall({ m }: { m: Quiet }) {
  const ref = useSeen<HTMLDivElement>();
  const a = flat(m.id.call[0]?.args), b = flat(m.en.call[0]?.args), steps = m.id.steps, total = steps.reduce((x, s) => x + Math.max(s.ms, 18), 0);
  let at = 0;
  const last = steps.map((s) => s.kind).lastIndexOf("tool");
  return (
    <div className="fall" ref={ref}>
      <div className="fall-head"><span>What Sentry recorded for the wrong answer</span><span>{Math.round(steps.reduce((x, s) => x + s.ms, 0))} ms</span></div>
      {steps.map((s, i) => {
        const w = Math.max(s.ms, 18) / total, left = at;
        at += w;
        return (
          <div key={i} className={i === last ? "step key-step" : "step"}>
            <span className="ok"><Icon name="check" /></span>
            <span className="what"><Icon name={s.kind === "tool" ? "tool" : "chip"} />{s.kind === "tool" ? s.name : "model call"}</span>
            <span className="lane"><i style={{ "--l": left, "--w": w, "--i": i } as CSSProperties} /></span>
            <span className="ms">{s.ms < 1 ? "<1" : Math.round(s.ms)} ms</span>
            {i === last && (
              <div className="args">
                {[...new Set([...Object.keys(b), ...Object.keys(a)])].map((k) => a[k] === undefined
                  ? <b key={k} className="gone">{k} {String(b[k])}<small>never sent</small></b>
                  : <b key={k} className={String(a[k]) === String(b[k]) ? "" : "gone"}>{k} {String(a[k])}</b>)}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

function Traces() {
  const [open, setOpen] = useState<number | null>(null);
  const dlg = useRef<HTMLDialogElement>(null), m = v1?.quiet_mistake;
  useEffect(() => { if (open !== null) dlg.current?.showModal(); else dlg.current?.close(); }, [open]);
  return (
    <Section id="traces" title={<>What the <em>traces</em> showed</>} line={m ? "Every step says OK. The answer is still wrong." : undefined}>
      {m && <Waterfall m={m} />}
      {!screens.length ? <Waiting>Screenshots from Sentry follow here.</Waiting> : (
        <div className="wall">{screens.map(({ name, url, caption, size: [W, H], focus: [x, y, w, h], span }, i) => (
          <figure key={name} style={{ "--span": span } as CSSProperties}>
            <button onClick={() => setOpen(i)} aria-label={`Open the whole screenshot: ${caption}`} style={{ aspectRatio: `${w} / ${h}` }}>
              <img src={url} alt={caption} width={W} height={H} loading="lazy" style={{ width: `${(W / w) * 100}%`, left: `${(-x / w) * 100}%`, top: `${(-y / h) * 100}%` }} />
            </button>
            <figcaption>{caption}</figcaption>
          </figure>))}
        </div>
      )}
      <dialog ref={dlg} onClose={() => setOpen(null)} onClick={() => setOpen(null)}>{open !== null && <><img src={screens[open].url} alt={screens[open].caption} /><p>{screens[open].caption}</p></>}</dialog>
    </Section>
  );
}

// ---------------------------------------------------------------- the slip check
function Caught() {
  const ref = useSeen<HTMLDivElement>(), c = check?.fresh;
  if (!check || !c) return null;
  const old = check.waiting ? [] : Object.entries(check.recorded), aside = Object.keys(check.set_aside ?? {}).length;
  return (
    <Section id="check" soft title={<>Making them <em>red</em></>} line="A second model reads only the user's words. Code compares that with what the tools used.">
      <div className="walls catch" ref={ref}>
        <div className="row">
          <h3>Wrong answers</h3>
          <Dots marks={Array(c.silent_caught).fill(false)} total={c.silent_wrong} />
          <p><strong>{c.silent_caught}</strong> of {c.silent_wrong} caught</p>
        </div>
        <div className="row">
          <h3>Right answers</h3>
          <Dots marks={Array(c.right).fill(true)} />
          <p><strong>{c.false_alarms}</strong> false alarms in {c.right}</p>
        </div>
        <p className="key">New questions, written after the check was built. None of these mistakes showed an error before.</p>
      </div>
      {redProof.map((s) => <figure key={s.name} className="proof"><div className="scroller"><img src={s.url} alt={s.caption} width={s.size[0]} height={s.size[1]} loading="lazy" /></div><figcaption>{s.caption}</figcaption></figure>)}
      <More label="The fine print">
        <ul className="fails">
          <li>The second model can misread the user too. It is one more call per message.{!!check.unreadable && ` For ${check.unreadable} recorded messages it gave nothing usable, and the check stayed silent.`}</li>
          {!!aside && <li>One new question was set aside: "next Thursday" can mean two dates.</li>}
          {c.other_language > 0 && <li>It also marks replies in the wrong language: {c.other_language_caught} of {c.other_language}.</li>}
          {old.map(([v, s]) => <li key={v}>Replayed over the {s.runs} recorded conversations {v === "v1" ? "before" : "after"} the fix: {s.silent_caught} of {s.silent_wrong} caught, {s.false_alarms} false alarms in {s.right} right answers. The check was built after reading these mistakes.</li>)}
        </ul>
      </More>
    </Section>
  );
}

// ---------------------------------------------------------------- verification
const MODE: Record<string, string> = { matrix: "Benchmark runs", plain: "Plain call", stream: "Streaming", stream_include_usage: "Streaming, usage requested", with_raw_response: "with_raw_response" };
function Verification() {
  const ref = useSeen<HTMLDivElement>();
  const F: [string, string][] = [["gen_ai.usage.input_tokens", "Input"], ["gen_ai.usage.output_tokens", "Output"], ["gen_ai.usage.total_tokens", "Total"], ["gen_ai.response.model", "Model"]];
  const share = verify?.calls ? verify.exact / verify.calls : 0;
  return (
    <Section id="verify" soft title={<>Can you <em>trust</em> the meter?</>} line={!verify?.calls ? undefined : share === 1 ? "Yes. Every single call matched." : blind.length && blind.reduce((n, b) => n + b.calls, verify.exact) === verify.calls ? "Yes, with one blind spot." : `${n0(verify.exact)} of ${n0(verify.calls)} calls matched.`}>
      {!verify?.calls ? <Waiting>The comparison runs after the first real calls are in Sentry.</Waiting> : (
        <>
          <div className="meter" ref={ref}>
            <div className="end-a"><Icon name="chip" /><h3>Groq</h3><p>What the provider sent</p></div>
            <svg viewBox="0 0 240 240" role="img" aria-label={`${verify.exact} of ${verify.calls} calls match`}>
              {Array.from({ length: 90 }, (_, i) => <line key={i} className={i < Math.floor(90 * share) ? "hit" : "miss"} style={{ "--i": i } as CSSProperties} x1="120" y1="8" x2="120" y2="26" transform={`rotate(${i * 4} 120 120)`} />)}
              <text x="120" y="128">{n0(verify.exact)}</text><text className="of" x="120" y="156">of {n0(verify.calls)} match</text>
            </svg>
            <div className="end-b"><Icon name="eye" /><h3>Sentry</h3><p>What the trace stored</p></div>
          </div>
          {blind.map((b) => (
            <div key={b.mode} className="blind">
              <div><h3>The <em>blind spot</em></h3><p>Call the model through <code>{b.mode}</code> and the tokens never arrive.</p></div>
              <dl><div><dt>Groq sent</dt><dd>{n0(b.sent)}</dd></div><div className="gone"><dt>Sentry stored</dt><dd>nothing</dd></div></dl>
            </div>))}
          {blind.length > 0 && proof.map((s) => <figure key={s.name} className="proof"><div className="scroller"><img src={s.url} alt={s.caption} width={s.size[0]} height={s.size[1]} loading="lazy" /></div><figcaption>{s.caption}</figcaption></figure>)}
          <More label="Field by field">
            <div className="scroller"><table>
              <thead><tr><th>How the model was called</th><th>Calls</th><th>Found in Sentry</th>{F.map(([, n]) => <th key={n}>{n}</th>)}<th>All fields match</th></tr></thead>
              <tbody>{Object.entries(verify.groups).map(([k, g]) => (
                <tr key={k}><th>{MODE[k] ?? k}</th><td>{g.calls}</td><td>{g.found}</td>{F.map(([f]) => <td key={f}>{g.fields[f]?.match ?? 0} / {g.found}</td>)}<td>{g.exact} / {g.calls}</td></tr>))}</tbody>
            </table></div>
            {verify.tools && <p className="fine">Tool calls: Sentry and our own log agree in {verify.tools.calls_match} of {verify.tools.conversations} conversations.</p>}
          </More>
        </>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- before and after
const FIX: [string, string, string, string][] = [
  ["copies, express", "optional", "required", "The model has to say it"],
  ["Tool reply", "total", "total, and what it charged for", "A gap becomes visible"],
  ["Day after tomorrow", "the model works it out", "the tool works it out", "In any language"],
];
/** What the fix did to the language of the replies and to the token count. Shown whichever way it went. */
function Slips() {
  const m = summary.matched, ref = useSeen<HTMLDivElement>();
  if (!m) return null;
  const { runs, slips: [a, b] } = m.en, [ta, tb] = m.all.tokens_per_run, worse = +(b > a) + +(tb > ta), top = Math.max(ta, tb);
  const bars = (rows: [string, number, string][]) => rows.map(([n, w, x]) => (
    <div key={n} className={n === "After" ? "vs id" : "vs"}><span>{n}</span><i style={{ "--w": w } as CSSProperties} /><b>{x}</b></div>));
  return (
    <div className="slips-lang" ref={ref}>
      <h3>{worse === 2 ? <>Two things got <em>worse</em></> : worse ? <>One thing got <em>worse</em></> : <>Nothing got <em>worse</em></>}</h3>
      <div className="slip-bars"><p>Asked in English, answered in Indonesian</p>{bars([["Before", a / runs, `${a} of ${runs}`], ["After", b / runs, `${b} of ${runs}`]])}</div>
      <div className="slip-bars"><p>Tokens per conversation</p>{bars([["Before", ta / top, n0(ta)], ["After", tb / top, n0(tb)]])}</div>
    </div>
  );
}

function Fix() {
  const ref = useSeen<HTMLDivElement>();
  const a = prompt("v1")?.trim().split("\n"), b = prompt("v2")?.trim().split("\n");
  const diff = a && b ? [...a.filter((l) => l && !b.includes(l)).map((l) => ["del", l] as const), ...b.filter((l) => l).map((l) => [a.includes(l) ? "same" : "ins", l] as const)] : null;
  const done = v2?.overall.pairs ?? 0;
  return (
    <Section id="fix" title={<>Before and <em>after</em></>} line={v2 ? "Three small changes to the tools." : "Three small changes. The second run is next."}>
      <div className="fixes">{FIX.map(([what, old, now, why]) => (
        <div key={what} className="fix"><h3>{what}</h3><p className="old">{old}</p><p className="now">{now}</p><small>{why}</small></div>))}
      </div>
      {v1 && (
        <div className="ba" ref={ref}>
          {(["en", "id"] as const).map((l) => (
            <div key={l}>
              <h3>{l === "en" ? "English" : "Indonesian"}</h3>
              <div className="ba-row"><span>Before</span><Dots marks={(v1.grid ?? []).map((g) => g[l === "en" ? 2 : 3])} /><b>{v1.overall[l].wrong}</b></div>
              <div className="ba-row"><span>After</span><Dots marks={(v2?.grid ?? []).map((g) => g[l === "en" ? 2 : 3])} total={v2 ? undefined : v1.grid?.length} /><b>{v2 ? v2.overall[l].wrong : "?"}</b></div>
            </div>))}
          <p className="key"><i className="bad" /> wrong answer {done < planned ? <><i className="todo" /> not run yet {v2 && <em>Preliminary: {done} of {planned} pairs</em>}</> : <><i className="good" /> right answer</>}</p>
        </div>
      )}
      {v2 && <Slips />}
      {v1 && v2 && (
        <More label="Before and after in numbers">
          <div className="scroller"><table>
            <thead><tr><th>Language</th><th>Version</th><th>Pairs</th><th>Tokens / run</th><th>Tool calls failed</th><th>Wrong</th></tr></thead>
            <tbody>{(["en", "id"] as const).flatMap((l) => [v1, v2].map((v, i) => { const s = v!.overall[l]; return (
              <tr key={l + i} className={i ? "id" : "en"}>{!i && <th rowSpan={2}>{l === "en" ? "English" : "Indonesian"}</th>}<td>{i ? "After" : "Before"}</td><td>{v!.overall.pairs}</td><td>{n0(s.tokens_per_run)}</td><td>{s.tool_failures} / {s.tool_calls}</td><td>{s.wrong}</td></tr>); }))}</tbody>
          </table></div>
        </More>)}
      {diff && <More label="The prompt, line by line"><pre className="diff">{diff.map(([t, l], i) => t === "del" ? <del key={i}>{l}</del> : t === "ins" ? <ins key={i}>{l}</ins> : <span key={i}>{l}</span>)}</pre></More>}
    </Section>
  );
}

// ---------------------------------------------------------------- method
function Method() {
  const ref = useSeen<HTMLOListElement>();
  const flow: [string, ReactNode, string][] = [
    ["ask", summary.tasks, "questions"], ["globe", 2, "languages"], ["chip", summary.plan.models.length, "open models"],
    ["eye", summary.tasks * 2 * summary.plan.models.length * summary.plan.repeats, "conversations per version"], ["check", 0, "AI judges. Code checks every answer"]];
  return (
    <Section id="method" soft title={<>How it was <em>measured</em></>}>
      <ol className="flow" ref={ref}>{flow.map(([ico, n, label], i) => <li key={label} style={{ "--i": i } as CSSProperties}><Icon name={ico} /><strong>{n}</strong><span>{label}</span></li>)}</ol>
      <ul className="limits"><li>Fictional office data</li><li>{summary.plan.repeats === 1 ? "One run each" : `${summary.plan.repeats} runs each`}</li><li>Small task set</li><li>Costs are estimates</li></ul>
      <p className="fine"><a href={file("docs/METHOD.md")}>Full method and limitations</a></p>
    </Section>
  );
}

// ---------------------------------------------------------------- business and plan
function Business() {
  const cards: [string, string, string, string, string[]][] = [
    ["box", "Open source", "Free", "", ["Your own tasks", "Any language", "Runs on Sentry traces"]],
    ["search", "Audit", "$300 to $1,000", "per audit", ["Mistakes by language", "The step that failed", "The fix"]],
    ["bell", "Team", "$49", "per month", ["Runs in CI", "Every prompt change", "Alert when a language slips"]],
  ];
  return (
    <Section id="business" title={<>Who <em>pays</em></>} line="Teams whose users don't write in English.">
      <div className="cards">{cards.map(([ico, name, price, per, points]) => (
        <div key={name} className="slip-shadow"><div className="perforated paper"><div className="slip offer">
          <Icon name={ico} /><h3>{name}</h3><strong>{price}{per && <small>{per}</small>}</strong>
          <ul>{points.map((p) => <li key={p}><Icon name="check" />{p}</li>)}</ul>
        </div></div></div>))}
      </div>
      <p className="fine">Prices are hypotheses. Nobody has paid them yet.</p>
    </Section>
  );
}

function Plan() {
  const ref = useSeen<HTMLOListElement>();
  const steps: [string, string, string][] = [["pen", "Now", "Article and code"], ["pin", "First", "Indonesian developers"], ["map", "Then", "Thai, Vietnamese, Tagalog"], ["globe", "Later", "A public benchmark, always fresh"]];
  return (
    <Section id="plan" soft title={<>Where it goes <em>next</em></>}>
      <ol className="road" ref={ref}>{steps.map(([ico, when, what], i) => <li key={when} style={{ "--i": i } as CSSProperties}><span><Icon name={ico} /></span><h3>{when}</h3><p>{what}</p></li>)}</ol>
    </Section>
  );
}

function Footer() {
  const ref = useFit();
  const n = summary.runs_done;
  const L = ({ to, children }: { to: string | null; children: ReactNode }) => (to ? <a href={to}>{children}</a> : <span className="soon">{children}, soon</span>);
  return (
    <footer className="end">
      <div className="links">
        <div><h3>Project</h3><L to={LINKS.article}>Article on DEV</L><L to={LINKS.video}>Demo video</L><a href={LINKS.github}>GitHub</a></div>
        <div><h3>Method</h3><a href={file("tasks/tasks.jsonl")}>Tasks and answer keys</a><a href="#verify">Verification</a><a href={file("results/summary.json")}>Raw results (JSON)</a></div>
        <div><h3>Built with</h3><a href="https://docs.sentry.io/platforms/python/agent-tracing/">Sentry Agent Tracing</a><a href="https://groq.com">Groq</a><a href="https://www.blender.org">Blender</a><a href="https://www.remotion.dev">Remotion</a></div>
        <div className="legal">
          <p>Built for the Sentry Agent Tracing Challenge on DEV.</p>
          <p>Tasks use fictional service data. Cost figures are estimates from public pricing. {n ? `Results come from ${n} runs, ${summary.first_run} to ${summary.last_run}.` : "Results are not in yet."}</p>
          <p>MIT license. Fonts: Instrument Serif, Inter, TASA Orbiter, Archivo and JetBrains Mono, all under the SIL Open Font License.</p>
          <p>© 2026 Sanny Dermawan</p>
        </div>
      </div>
      <div className="wordmark"><span ref={ref as never}>Token <em>Tariff</em></span></div>
    </footer>
  );
}

export const After = () => <><Results /><Receipts /><Traces /><Caught /><Verification /><Fix /><Method /><Business /><Plan /><Footer /></>;
