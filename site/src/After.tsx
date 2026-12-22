import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { file, LINKS } from "./links.ts";
import { Scratch } from "./Scratch.tsx";
import { useFit } from "./useFit.ts";
import { type Compare, type Shown, model, n0, prompt, screens, sec, signed, summary, times, v1, v2, verify } from "./data.ts";

const partial = summary.status === "partial";

function Section({ id, tone, title, children, intro }: { id: string; tone: "red" | "ink"; title: ReactNode; intro?: ReactNode; children: ReactNode }) {
  return (
    <section id={id} className={`sec ${tone}`}>
      <h2>{title}</h2>
      {intro && <p className="intro">{intro}</p>}
      {children}
    </section>
  );
}
const Waiting = ({ children }: { children: ReactNode }) => <p className="waiting">{children}</p>;

// ---------------------------------------------------------------- results
function Big({ label, en, id, delta, note }: { label: string; en: string; id: string; delta: string; note: string }) {
  return (
    <div className="big">
      <h3>{label}</h3>
      <strong>{delta}</strong>
      <dl><div><dt>English</dt><dd>{en}</dd></div><div><dt>Bahasa</dt><dd>{id}</dd></div></dl>
      <p>{note}</p>
    </div>
  );
}

function Results() {
  if (!v1) return (
    <Section id="results" tone="red" title={<>The <em>bill</em></>}>
      <Waiting>No bill yet. The agent and all {summary.tasks} task pairs are ready, and the first real runs have not finished. Numbers appear here only after they are measured.</Waiting>
    </Section>
  );
  const { en, id, tariff, pairs } = v1.overall;
  const ci = tariff.tokens_pct_ci95;
  const rows: [string, Compare | null][] = [["All models", v1.overall], ...Object.entries(v1.by_model).map(([m, c]) => [model(m), c] as [string, Compare | null])];
  return (
    <Section id="results" tone="red" title={<>The <em>bill</em></>}
      intro={<>{pairs} task pairs, before any fix. Same agent, same tools, same answer key.{partial && <> Preliminary: {summary.runs_done} of {summary.runs_planned} conversations have run.</>}</>}>
      <div className="bigs">
        <Big label="Wrong answers" delta={times(en.wrong, id.wrong)} en={`${en.wrong} of ${en.runs}`} id={`${id.wrong} of ${id.runs}`}
          note={`Checked by code. In ${tariff.only_id_wrong} pairs only the Bahasa side was wrong, in ${tariff.only_en_wrong} only the English side.`} />
        <Big label="Wrong with no error" delta={times(en.silent_wrong, id.silent_wrong)} en={`${en.silent_wrong} of ${en.wrong}`} id={`${id.silent_wrong} of ${id.wrong}`}
          note={`Wrong answers where every model call and every tool call reported success.${en.silent_wrong * 2 > en.wrong && id.silent_wrong * 2 > id.wrong
            ? " Most mistakes were silent in both languages. Bahasa has more of them because it has more mistakes." : ""}`} />
        <Big label="Tokens per conversation" delta={signed(tariff.tokens_pct)} en={n0(en.tokens_per_run)} id={n0(id.tokens_per_run)}
          note={ci ? `95% of resampled task sets fall between ${signed(ci[0])} and ${signed(ci[1])}.` : "Too few pairs for an interval yet."} />
      </div>
      <div className="scroller"><table>
        <thead><tr><th>Model</th><th>Language</th><th>Runs</th><th>Tokens / run</th><th>Median model time</th><th>Tool calls failed</th><th>Retries</th><th>Wrong</th><th>Est. cost / 1,000 runs</th></tr></thead>
        <tbody>{rows.flatMap(([name, c]) => c ? (["en", "id"] as const).map((l) => (
          <tr key={name + l} className={l}>
            {l === "en" && <th rowSpan={2}>{name}</th>}
            <td>{l === "en" ? "English" : "Bahasa"}</td><td>{c[l].runs}</td><td>{n0(c[l].tokens_per_run)}</td><td>{sec(c[l].median_model_latency_s)}</td>
            <td>{c[l].tool_failures} / {c[l].tool_calls}</td><td>{c[l].retries}</td><td>{c[l].wrong}</td><td>${c[l].est_cost_usd_per_1000_runs.toFixed(2)}</td>
          </tr>)) : [])}</tbody>
      </table></div>
    </Section>
  );
}

// ---------------------------------------------------------------- receipts
function Slip({ lang, s }: { lang: "en" | "id"; s: Shown }) {
  const t = lang === "en"
    ? { head: "English", ask: "Question", rows: ["Input tokens", "Output tokens", "Model calls", "Model time", "Tool calls", "Failed", "Misread"], total: "Total tokens", ok: "Answer correct", bad: "Answer wrong" }
    : { head: "Bahasa", ask: "Pertanyaan", rows: ["Token masuk", "Token keluar", "Panggilan model", "Waktu model", "Panggilan alat", "Gagal", "Salah baca"], total: "Total token", ok: "Jawaban benar", bad: "Jawaban salah" };
  const v = [n0(s.input_tokens), n0(s.output_tokens), s.model_calls, sec(s.model_latency_s), s.tool_calls, s.tool_failures, s.misreads];
  return (
    <div className="slip">
      <h3>{t.head}</h3>
      <small>{t.ask}</small>
      {s.question.map((q) => <q key={q} lang={lang}>{q}</q>)}
      <hr />
      <dl>{t.rows.map((r, i) => <div key={r}><dt>{r}</dt><dd>{v[i]}</dd></div>)}</dl>
      <hr />
      <dl className="total"><div><dt>{t.total}</dt><dd>{n0(s.tokens)}</dd></div></dl>
      <p className={s.correct ? "ok" : "bad"}>{s.correct ? t.ok : t.bad}</p>
    </div>
  );
}

function Receipts() {
  const paint = useCallback((c: CanvasRenderingContext2D, w: number, h: number) => {
    c.globalCompositeOperation = "source-over";
    c.fillStyle = "#FF0005";
    c.fillRect(0, 0, w, h);
    c.textAlign = "center";
    c.fillStyle = "rgba(0,0,0,.2)";
    c.font = `400 ${w * 0.4}px "Instrument Serif", serif`;
    c.fillText("ID", w / 2, h * 0.5);
    c.fillStyle = "#fff";
    c.font = '700 18px "Inter Variable", sans-serif';
    c.fillText("SCRATCH FOR THE BAHASA TAX", w / 2, h - 44);
  }, []);
  const s = v1?.showcase;
  return (
    <Section id="receipts" tone="ink" title={<>Two <em>receipts</em></>}
      intro={s ? <>One real pair, task {s.task_id} on {model(s.model)}. It is the pair closest to the median, so it is typical, not the worst one.</> : undefined}>
      {!s ? <Waiting>The two receipts print after the first real pair has run.</Waiting> : (
        <div className="slips">
          <div className="slip-shadow"><div className="perforated paper"><Slip lang="en" s={s.en} /></div></div>
          <div className="slip-shadow tilt"><div className="perforated paper"><Scratch paint={paint} brush={40} label="Scratch to see the Bahasa receipt"><Slip lang="id" s={s.id} /></Scratch></div></div>
        </div>
      )}
      {s && <p className="after-slips">Token difference for this pair, Bahasa against English: {signed(s.tokens_pct)}.</p>}
    </Section>
  );
}

// ---------------------------------------------------------------- traces
function Quiet({ m }: { m: NonNullable<NonNullable<typeof v1>["quiet_mistake"]> }) {
  const flat = (a: Record<string, unknown> = {}): [string, string][] => Object.entries(a).flatMap(([k, v]) => v && typeof v === "object" ? flat(v as Record<string, unknown>) : [[k, String(v)] as [string, string]]);
  const en = new Map(flat(m.en.call[0]?.args)), id = new Map(flat(m.id.call[0]?.args)), keys = [...new Set([...en.keys(), ...id.keys()])];
  const fields = m.wrong_fields.filter((f) => f !== "documents");
  const money = (f: string, x: unknown) => (f.endsWith("_idr") ? `Rp${Number(x).toLocaleString("en-US")}` : String(x ?? ""));
  const names: Record<string, string> = { total_idr: "total told", change_idr: "change told", date: "date told", time: "time told" };
  return (
    <div className="quiet">
      <p className="quiet-lead">A mistake with nothing red in it.</p>
      <p className="fine">Task {m.task_id}, the same on {m.models.map(model).join(" and ")}. Below is what the model passed to the tool and what the user was told.</p>
      <div className="scroller"><table>
        <thead><tr><th></th><th>English</th><th>Bahasa</th></tr></thead>
        <tbody>
          <tr><th>asked</th><td>{m.en.question.at(-1)}</td><td lang="id">{m.id.question.at(-1)}</td></tr>
          {keys.map((k) => <tr key={k} className={en.get(k) === id.get(k) ? "" : "off"}><th>{k}</th><td>{en.get(k) ?? "left out"}</td><td>{id.get(k) ?? "left out"}</td></tr>)}
          <tr><th>tool said</th><td>ok</td><td>ok</td></tr>
          {fields.map((f) => <tr key={f} className="off"><th>{names[f] ?? f}</th><td>{money(f, m.en.result?.[f])}</td><td>{money(f, m.id.result?.[f])}</td></tr>)}
        </tbody>
      </table></div>
    </div>
  );
}

function Traces() {
  const [open, setOpen] = useState<number | null>(null);
  const dlg = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (open !== null) dlg.current?.showModal(); else dlg.current?.close(); }, [open]);
  return (
    <Section id="traces" tone="red" title={<>What the <em>traces</em> showed</>} intro={`Every conversation is one Sentry trace.${screens.length ? " The screenshots are from the project's own Sentry account." : ""}`}>
      {v1?.quiet_mistake && <Quiet m={v1.quiet_mistake} />}
      {!screens.length ? <Waiting>The traces of the first runs are in Sentry. Screenshots follow here when the runs are complete.</Waiting> : (
        <div className="wall">{screens.map((s, i) => (
          <figure key={s.name}><button onClick={() => setOpen(i)} aria-label={`Enlarge: ${s.caption || s.name}`}><img src={s.url} alt={s.caption} loading="lazy" /></button><figcaption>{s.caption}</figcaption></figure>
        ))}</div>
      )}
      <dialog ref={dlg} onClose={() => setOpen(null)} onClick={() => setOpen(null)}>
        {open !== null && <><img src={screens[open].url} alt={screens[open].caption} /><p>{screens[open].caption}</p></>}
      </dialog>
    </Section>
  );
}

// ---------------------------------------------------------------- verification
const MODES: Record<string, string> = { matrix: "Benchmark runs", plain: "Probe: plain call", stream: "Probe: streaming", stream_include_usage: "Probe: streaming with include_usage", with_raw_response: "Probe: with_raw_response" };
const FIELD: [string, string][] = [["gen_ai.usage.input_tokens", "Input"], ["gen_ai.usage.output_tokens", "Output"], ["gen_ai.usage.total_tokens", "Total"], ["gen_ai.response.model", "Model"]];

function Verification() {
  return (
    <Section id="verify" tone="ink" title={<>Can you trust <em>the meter?</em></>}
      intro="A probe below the SDK saves the usage numbers exactly as the provider sent them. Then each call is compared with the span Sentry stored.">
      {!verify || !verify.calls ? <Waiting>The comparison runs after the first real calls are in Sentry.</Waiting> : (
        <>
          <p className="verdict"><strong>{n0(verify.exact)} / {n0(verify.calls)}</strong> calls match the provider on every field.</p>
          <div className="scroller"><table>
            <thead><tr><th>How the model was called</th><th>Calls</th><th>Found in Sentry</th>{FIELD.map(([, l]) => <th key={l}>{l}</th>)}<th>All fields match</th></tr></thead>
            <tbody>{Object.entries(verify.groups).map(([k, g]) => (
              <tr key={k}><th>{MODES[k] ?? k}</th><td>{g.calls}</td><td>{g.found}</td>{FIELD.map(([f]) => <td key={f}>{g.fields[f]?.match ?? 0} / {g.found}</td>)}<td>{g.exact} / {g.calls}</td></tr>
            ))}</tbody>
          </table></div>
          {verify.tools && <p className="fine">Tool calls: Sentry and our own log agree in {verify.tools.calls_match} of {verify.tools.conversations} conversations, and on failed calls in {verify.tools.failures_match} of {verify.tools.conversations}.</p>}
        </>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- fix
function Diff() {
  const a = prompt("v1")?.trim().split("\n"), b = prompt("v2")?.trim().split("\n");
  if (!a || !b) return null;
  const inA = new Set(a), inB = new Set(b);
  return (
    <pre className="diff" aria-label="System prompt, version 1 to version 2">
      {a.filter((l) => l && !inB.has(l)).map((l, i) => <del key={`a${i}`}>{l}</del>)}
      {b.filter(Boolean).map((l, i) => (inA.has(l) ? <span key={i}>{l}</span> : <ins key={i}>{l}</ins>))}
    </pre>
  );
}

function Fix() {
  return (
    <Section id="fix" tone="red" title={<>Before and <em>after</em></>} intro={v1 && v2 ? "The same matrix, run again after the fix." : undefined}>
      {!v1 || !v2 ? <Waiting>The fix is chosen from what the first traces show. Then the same tasks run again, and both versions appear here side by side.</Waiting> : (
        <>
          <div className="scroller"><table>
            <thead><tr><th>Language</th><th></th><th>Tokens / run</th><th>Tool calls failed</th><th>Misread</th><th>Retries</th><th>Wrong</th></tr></thead>
            <tbody>{(["en", "id"] as const).flatMap((l) => [v1, v2].map((v, i) => { const s = v.overall[l]; return (
              <tr key={l + i} className={i ? "id" : "en"}>{!i && <th rowSpan={2}>{l === "en" ? "English" : "Bahasa"}</th>}<td>{i ? "After" : "Before"}</td>
                <td>{n0(s.tokens_per_run)}</td><td>{s.tool_failures} / {s.tool_calls}</td><td>{s.misread_calls}</td><td>{s.retries}</td><td>{s.wrong} / {s.runs}</td></tr>); }))}</tbody>
          </table></div>
          <Diff />
        </>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- method, business
function Method() {
  const when = summary.first_run ? (summary.first_run === summary.last_run ? summary.first_run : `${summary.first_run} to ${summary.last_run}`) : null;
  return (
    <Section id="method" tone="ink" title={<>How it was <em>measured</em></>}>
      <div className="cols">
        <div><h3>The tasks</h3><p>{summary.tasks} pairs about documents, fees and appointments at a fictional office. Both sides of a pair use the same form: digits against digits, words against words, each the way its speakers write them.</p></div>
        <div><h3>The agent</h3><p>A plain tool loop on open-weight models from Groq: {summary.plan.models.map(model).join(", ")}. Temperature is 0. Three tools, with English-first parsing in the first version, as such tools are often written.</p></div>
        <div><h3>The check</h3><p>Answer keys are computed by code and answers are checked by code. No model grades anything. Only complete pairs are compared.</p></div>
        <div><h3>The limits</h3><p>The service data is fictional. Thirty tasks is a small set. Each cell runs {summary.plan.repeats === 1 ? "once" : `${summary.plan.repeats} times`}, because the free plan allows 100 requests a day per model. {v2 && "The fix was written after reading 131 of the 180 first conversations and was tested on the same tasks. "}Costs are estimates from <a href={summary.prices.source}>public prices</a>.</p></div>
      </div>
      <p className="fine">{when ? `${summary.runs_done} conversations, run ${when}. ` : "No runs yet. "}<a href={file("docs/METHOD.md")}>Full method and limitations</a></p>
    </Section>
  );
}

function Business() {
  return (
    <Section id="business" tone="red" title={<>Who pays <em>the tariff</em></>} intro="Any team whose agent serves people who do not write in English. The prices below are hypotheses. Nobody has paid them yet.">
      <div className="cards">
        <div className="slip-shadow"><div className="perforated paper"><div className="slip"><h3>Open source</h3><strong>Free</strong><p>A command line tool that runs a set of agent tasks in several languages and prints the tariff from Sentry traces.</p></div></div></div>
        <div className="slip-shadow"><div className="perforated paper"><div className="slip"><h3>Audit</h3><strong>$300 to $1,000</strong><p>For startups in Southeast Asia. A report per language: tokens, waiting time, wrong answers, the steps that went wrong, and the fixes.</p><small>Hypothesis, per audit</small></div></div></div>
        <div className="slip-shadow"><div className="perforated paper"><div className="slip"><h3>Team</h3><strong>$49</strong><p>The tariff measured in CI on every prompt or model change, with an alert when one language falls behind.</p><small>Hypothesis, per month</small></div></div></div>
      </div>
    </Section>
  );
}

function Plan() {
  const steps: [string, string][] = [
    ["Launch", "The write-up on DEV, then a short version on X and LinkedIn with the film as a clip."],
    ["Indonesia first", "Developer groups for AI, Python and startups. The message: find out what your agent gets wrong in Indonesian before your users do."],
    ["Southeast Asia", "Thai, Vietnamese and Tagalog as a public benchmark that is refreshed on a schedule."],
    ["Sentry's community", "A showcase entry and a contribution to the agent tracing examples."],
    ["What we count", "Repository stars, teams that run the tool, and audit requests."],
  ];
  return (
    <Section id="plan" tone="ink" title={<>Where it goes <em>next</em></>}>
      <ol className="steps">{steps.map(([h, t]) => <li key={h}><h3>{h}</h3><p>{t}</p></li>)}</ol>
    </Section>
  );
}

// ---------------------------------------------------------------- footer
const Out = ({ href, children }: { href: string | null; children: ReactNode }) =>
  href ? <a href={href} target="_blank" rel="noreferrer">{children}</a> : <span className="soon">{children}, not out yet</span>;

function Footer() {
  const ref = useFit(0.24, 0.5);
  const n = summary.runs_done;
  return (
    <footer className="end">
      <div className="links">
        <div><h3>Project</h3><Out href={LINKS.article}>Read the article on DEV</Out><Out href={LINKS.video}>Demo video</Out><Out href={LINKS.github}>GitHub</Out></div>
        <div><h3>Method</h3><Out href={file("tasks/tasks.jsonl")}>Tasks and answer keys</Out><a href="#verify">Verification</a><Out href={file("results/summary.json")}>Raw results (JSON)</Out></div>
        <div><h3>Built with</h3><Out href="https://docs.sentry.io/platforms/python/agent-tracing/">Sentry Agent Tracing</Out><Out href="https://groq.com">Groq</Out><Out href="https://www.blender.org">Blender</Out><Out href="https://www.remotion.dev">Remotion</Out></div>
        <div className="legal">
          <p>Built for the Sentry Agent Tracing Challenge on DEV.</p>
          <p>Tasks use fictional service data. Cost figures are estimates from public pricing. {n ? `Results come from ${n} runs on ${summary.last_run}.` : "Results are not in yet."}</p>
          <p>MIT license. Fonts: Instrument Serif, Inter, TASA Orbiter, Archivo and JetBrains Mono, all under the SIL Open Font License.</p>
          <p>© 2026 Sanny Dermawan</p>
        </div>
      </div>
      <div className="wordmark"><span ref={ref as never}>Token <em>Tariff</em></span></div>
    </footer>
  );
}

export const After = () => <><Results /><Receipts /><Traces /><Verification /><Fix /><Method /><Business /><Plan /><Footer /></>;
