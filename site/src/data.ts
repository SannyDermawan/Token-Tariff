// Every number on the page comes from these files, written by the harness. Nothing is typed in by hand.
import summaryJson from "../../results/summary.json";

export type Side = {
  runs: number; tokens: number; tokens_per_run: number; output_tokens_per_run: number; model_calls: number;
  median_model_latency_s: number; mean_model_latency_s: number; tool_calls: number; tool_failures: number;
  tool_failure_rate: number | null; retries: number; misread_calls: number; runs_with_misread: number; correct: number;
  wrong: number; wrong_rate: number; silent_wrong: number; wrong_language_replies: number; est_cost_usd_per_1000_runs: number;
};
export type Compare = {
  pairs: number; en: Side; id: Side;
  tariff: { tokens_pct: number | null; tokens_pct_ci95: number[] | null; output_tokens_pct: number | null;
    latency_pct: number | null; cost_pct: number | null; only_en_wrong: number; only_id_wrong: number; sign_test_p: number | null };
};
export type Shown = {
  question: string[]; tokens: number; input_tokens: number; output_tokens: number; model_calls: number;
  model_latency_s: number; tool_calls: number; tool_failures: number; misreads: number; correct: boolean;
  est_cost_usd: number; tools: { tool: string | null; ok: boolean }[];
};
export type Step = { kind: "model" | "tool"; name?: string; ok?: boolean; ms: number; tokens?: number };
export type QuietSide = { steps: Step[]; question: string[]; call: { tool: string; args: Record<string, unknown> }[]; result: Record<string, unknown> | null; conversation_id: string };
export type Version = {
  grid?: [string, string, boolean, boolean][];
  quiet_mistake?: { task_id: string; model: string; models: string[]; wrong_fields: string[]; en: QuietSide; id: QuietSide } | null;
  overall: Compare; by_model: Record<string, Compare | null>; by_category: Record<string, Compare | null>;
  tools: Record<string, Record<string, { calls: number; failed: number }>>;
  showcase: { task_id: string; model: string; rule: string; tokens_pct: number | null; en: Shown; id: Shown } | null;
};
export type Summary = {
  generated_at: string; status: "empty" | "partial" | "complete"; runs_done: number; runs_planned: number; tasks: number;
  first_run?: string; last_run?: string; plan: { versions: string[]; models: string[]; repeats: number };
  prices: { source: string; read_on: string }; versions: Record<string, Version>;
  matched?: Record<"en" | "id", { runs: number; wrong: [number, number]; slips: [number, number] }> & {
    all: { runs: number; fixed: number; broke: number; sign_test_p: number | null; tokens_per_run: [number, number]; tokens_pct: number } } | null;
};
export type Verify = {
  generated_at: string; calls: number; found: number; exact: number;
  groups: Record<string, { calls: number; found: number; exact: number; fields: Record<string, Record<string, number>> }>;
  tools?: { conversations: number; calls_match: number; failures_match: number };
  differences?: { span_id: string; mode: string; field: string; raw: number | string | null; sentry: number | string | null }[];
};

export const summary = summaryJson as unknown as Summary;
const extra = import.meta.glob("../../results/verify.json", { eager: true, import: "default" }) as Record<string, Verify>;
export const verify: Verify | null = Object.values(extra)[0] ?? null;
export type Score = { runs: number; silent_wrong: number; silent_caught: number; right: number; false_alarms: number; other_language: number; other_language_caught: number };
export type Check = { reader: string; waiting: number; unreadable?: number; recorded: Record<string, Score>; fresh: Score | null; fresh_planned: number; set_aside?: Record<string, string> };
const slipFile = import.meta.glob("../../results/check/check.json", { eager: true, import: "default" }) as Record<string, Check>;
/** How the slip check did: on new tasks, and on the recorded conversations once every slip has been read. */
export const check: Check | null = Object.values(slipFile)[0] ?? null;
/** Ways of calling the model where Sentry stored the span but no token count, with one real example each. */
export const blind = Object.entries(verify?.groups ?? {}).flatMap(([mode, g]) => {
  const gone = verify!.differences?.find((d) => d.mode === mode && d.field === "gen_ai.usage.total_tokens" && d.sentry === null);
  return g.found && g.fields["gen_ai.usage.total_tokens"]?.missing === g.found && gone ? [{ mode, calls: g.calls, sent: Number(gone.raw) }] : [];
});
const shots = import.meta.glob("../../results/screens/*.{png,jpg,webp}", { eager: true, import: "default", query: "?url" }) as Record<string, string>;
type Shot = { caption: string; size: [number, number]; focus: [number, number, number, number]; span: number; of?: string };
const notes = import.meta.glob("../../results/screens/captions.json", { eager: true, import: "default" }) as Record<string, Record<string, Shot>>;
/** In the order of captions.json. "focus" is the part the thumbnail shows (x, y, width, height); a click opens the whole screenshot. */
const every = Object.entries(Object.values(notes)[0] ?? {}).flatMap(([name, n]) => {
  const url = Object.entries(shots).find(([p]) => p.endsWith(`/${name}`))?.[1];
  return url ? [{ name, url, ...n }] : [];
});
/** "of" names the section a screenshot belongs to. Without it, it hangs on the wall of traces. */
export const screens = every.filter((s) => !s.of);
export const proof = every.filter((s) => s.of === "verify");
export const redProof = every.filter((s) => s.of === "check");
const prompts = import.meta.glob("../../agent/prompts/*.md", { eager: true, import: "default", query: "?raw" }) as Record<string, string>;
export const prompt = (v: string) => Object.entries(prompts).find(([p]) => p.endsWith(`/${v}.md`))?.[1] ?? null;

export const v1 = summary.versions.v1 ?? null;
export const v2 = summary.versions.v2 ?? null;
/** True once every planned v1 pair has run. Before that the film makes no claim and shows no numbers. */
export const v1Done = !!v1 && v1.overall.pairs >= summary.tasks * summary.plan.models.length * summary.plan.repeats;

// ---- formatting
export const n0 = (x: number) => Math.round(x).toLocaleString("en-US");
export const signed = (x: number | null) => (x === null ? "n/a" : `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(Math.abs(x) >= 10 ? 0 : 1)}%`);
export const sec = (x: number) => `${x.toFixed(2)}s`;
export const model = (m: string) => m.split("/").pop()!;
export const times = (a: number, b: number) => {
  if (!a) return b ? `${b} vs 0` : "0 vs 0";
  const r = b / a;
  return `${r >= 10 ? r.toFixed(0) : r.toFixed(1)}×`;
};
