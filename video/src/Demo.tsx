// The demo video, 165 seconds. Every number is read from ../../results. The voice is added on top afterwards.
import type { CSSProperties, ReactNode } from "react";
import { AbsoluteFill, Easing, Img, interpolate, Sequence, staticFile, useCurrentFrame } from "remotion";
import summary from "../../results/summary.json";
import film from "../../site/src/film.json";

const RED = "#FF0005", BONE = "#F4ECE0", INK = "#0B0B0B";
const serif = '"Instrument Serif"', sans = '"Inter Variable"', mono = '"JetBrains Mono Variable"';
const PARTS = { ask: 20, film: 30, traces: 50, meter: 20, fix: 30, end: 15 };
export const SECONDS = Object.values(PARTS).reduce((a, b) => a + b, 0);

type S = any;
const s = summary as S, v1 = s.versions?.v1, v2 = s.versions?.v2;
const verifyCtx = (require as any).context("../../results", false, /^\.\/verify\.json$/);
const verify: S = verifyCtx.keys().length ? verifyCtx(verifyCtx.keys()[0]) : null;
const blind = Object.entries<S>(verify?.groups ?? {}).filter(([, g]) => g.found && g.fields["gen_ai.usage.total_tokens"]?.missing === g.found).map(([k]) => k);
const shotCtx = (require as any).context("../../results", true, /screens\/.*\.(png|jpg|webp)$/);

const capCtx = (require as any).context("../../results", true, /screens\/captions\.json$/);
const caps: Record<string, { caption: string; size: number[]; focus: number[]; of?: string }> = capCtx.keys().length ? capCtx(capCtx.keys()[0]) : {};
const names = Object.keys(caps).filter((n) => !caps[n].of), proof = Object.keys(caps).find((n) => caps[n].of === "verify");
const shotOf = (n: string): string => shotCtx(shotCtx.keys().find((k: string) => k.endsWith(`/${n}`)));
const shots: string[] = names.map(shotOf);

const ease = (f: number, a: number, b: number, from = 0, to = 1) =>
  interpolate(f, [a, b], [from, to], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
const n0 = (x: number) => Math.round(x).toLocaleString("en-US");

const Giant = ({ children, at = 0, size = 250 }: { children: ReactNode; at?: number; size?: number }) => {
  const f = useCurrentFrame();
  return <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, overflow: "hidden", textAlign: "center", color: BONE, font: `400 ${size}px/.95 ${serif}`, letterSpacing: "-.035em", whiteSpace: "nowrap" }}>
    <div style={{ transform: `translateY(${ease(f, at, at + 20, 105, 0)}%)`, paddingBottom: 18 }}>{children}</div>
  </div>;
};

// One real pair: the same request in both languages, and the total each person was told.
function Ask() {
  const f = useCurrentFrame(), m = v1?.quiet_mistake;
  const q: string[] = m ? [m.en.question.at(-1), m.id.question.at(-1)] : ["The same question, in English.", "The same question, in Indonesian."];
  const col = (i: number): CSSProperties => ({ flex: 1, padding: "110px 90px", color: i ? "#fff" : BONE, background: i ? "#1c1817" : INK });
  return <AbsoluteFill style={{ flexDirection: "row" }}>
    {["English", "Indonesian"].map((h, i) => {
      const t = q[i], shown = Math.floor(ease(f, 25 + i * 120, 110 + i * 120) * t.length), res = m?.[i ? "id" : "en"].result;
      return <div key={h} style={col(i)}>
        <div style={{ font: `400 96px/1 ${serif}` }}>{h}</div>
        <div style={{ font: `500 46px/1.35 ${sans}`, marginTop: 54, minHeight: 270 }}>{t.slice(0, shown)}</div>
        {res && <div style={{ opacity: ease(f, 290 + i * 60, 315 + i * 60), marginTop: 50 }}>
          <div style={{ font: `500 36px/1 ${sans}`, opacity: 0.7 }}>Total</div>
          <div style={{ font: `700 130px/1 ${mono}`, letterSpacing: "-.07em", marginTop: 18, color: i ? RED : "#fff" }}>Rp{n0(Number(res.total_idr))}</div>
          <div style={{ display: "inline-block", marginTop: 40, padding: "14px 30px", border: `5px solid ${i ? RED : "#2fa45a"}`, borderRadius: 12, color: i ? RED : "#2fa45a", font: `800 48px/1 ${sans}`, transform: "rotate(-4deg)" }}>{i ? "Wrong" : "Correct"}</div>
        </div>}
      </div>;
    })}
  </AbsoluteFill>;
}

const TITLES: [string, string][] = [["The Language", "Tax"], ["The", "Question"], ["The", "Watcher"], ["The", "Sixty"], ["The", "Receipt"], ["The", "Tariff"]];
const SOFT = "linear-gradient(90deg, transparent, #000 5%, #000 95%, transparent), linear-gradient(transparent, #000 5%, #000 95%, transparent)"; // no hard rim where the nearer picture ends
function FilmPart() {
  const f = useCurrentFrame(), total = PARTS.film * 30;
  const x = interpolate(f, [60, total - 60], [0, 120], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const i = Math.min(119, Math.floor(x)), u = x - i, pic = (n: number) => staticFile(`film/${String(n).padStart(4, "0")}.webp`);
  // Both neighbours are scaled to the same camera distance before they blend, so the walk does not pulse.
  const at = (a: number[]) => a[i] + (a[i + 1] - a[i]) * u, D = at(film.dist);
  const place = (n: number): CSSProperties => {
    const k = film.dist[n] / D, hz = 1080 * at(film.horizon) + (1920 * 35 / 36) * (at(film.height) - film.height[n]) / D;
    return { position: "absolute", width: 1920 * k, height: 1080 * k, left: 960 - 960 * k, top: hz - 1080 * k * film.horizon[n] };
  };
  const ch = Math.min(5, Math.floor(x / 24 + 0.5));
  const start = ch === 0 ? 0 : 60 + ((ch - 0.5) * 24 / 120) * (total - 120);
  return <AbsoluteFill style={{ background: RED }}>
    <Img src={pic(i + 1)} style={place(i + 1)} />
    <Img src={pic(i)} style={{ ...place(i), opacity: 1 - u, maskImage: SOFT, maskComposite: "intersect" }} />
    <Sequence key={ch} from={Math.round(start)} layout="none"><Giant size={ch ? 320 : 330}>{TITLES[ch][0]} <em>{TITLES[ch][1]}</em></Giant></Sequence>
  </AbsoluteFill>;
}

function Shot({ name, src, t, each }: { name: string; src: string; t: number; each: number }) {
  const { caption, size: [W, H], focus: [x, y, w, h] } = caps[name], z = Math.min(1740 / w, 800 / h, 2);
  return <AbsoluteFill style={{ background: INK, color: BONE, alignItems: "center", justifyContent: "center", gap: 48 }}>
    <div style={{ position: "relative", width: w * z, height: h * z, overflow: "hidden", borderRadius: 18, border: "2px solid #4a433f", opacity: ease(t, 0, 12), transform: `scale(${interpolate(t, [0, each], [0.97, 1])})` }}>
      <Img src={src} style={{ position: "absolute", width: W * z, height: H * z, left: -x * z, top: -y * z }} />
    </div>
    <div style={{ font: `500 48px/1.3 ${sans}`, textAlign: "center" }}>{caption}</div>
  </AbsoluteFill>;
}

/** Second half of the meter part: the blind spot as Sentry itself shows it. */
function Proof({ each }: { each: number }) {
  return proof ? <Shot name={proof} src={shotOf(proof)} t={useCurrentFrame()} each={each} /> : null;
}

function Traces() {
  const f = useCurrentFrame();
  if (!shots.length) return <Card tone={INK} head="Traces" body="Sentry screenshots are placed here after the first real runs." />;
  const each = (PARTS.traces * 30) / shots.length, i = Math.min(shots.length - 1, Math.floor(f / each)), t = f - i * each;
  return <Shot name={names[i]} src={shots[i]} t={t} each={each} />;
}

const Card = ({ tone, head, big, body }: { tone: string; head: ReactNode; big?: string; body: ReactNode }) => {
  const f = useCurrentFrame();
  return <AbsoluteFill style={{ background: tone, color: BONE, padding: "110px 100px" }}>
    <div style={{ font: `400 150px/1 ${serif}`, letterSpacing: "-.025em" }}>{head}</div>
    {big && <div style={{ font: `600 210px/1 ${mono}`, letterSpacing: "-.07em", whiteSpace: "nowrap", marginTop: 90, opacity: ease(f, 20, 45) }}>{big}</div>}
    <div style={{ font: `500 44px/1.4 ${sans}`, marginTop: 50, maxWidth: 1400, opacity: ease(f, 45, 70) }}>{body}</div>
  </AbsoluteFill>;
};

function Fix() {
  if (!s.matched) return <Card tone={INK} head={<>Before and <em>after</em></>} body="Filled in after both versions have run." />;
  const rows = (["en", "id"] as const).map((l) => [l === "en" ? "English" : "Indonesian", s.matched[l].wrong, s.matched[l].slips] as const);
  return <AbsoluteFill style={{ background: INK, color: "#fff", padding: "110px 100px" }}>
    <div style={{ font: `400 150px/1 ${serif}`, color: BONE }}>Before and <em>after</em></div>
    <table style={{ marginTop: 90, width: "100%", borderCollapse: "collapse", font: `600 54px/1 ${mono}`, letterSpacing: "-.04em" }}>
      <thead style={{ font: `500 34px/1 ${sans}`, letterSpacing: 0 }}><tr>{["", "Wrong answers", "Replies in the other language"].map((h) => <th key={h} style={{ textAlign: "left", paddingBottom: 30 }}>{h}</th>)}</tr></thead>
      <tbody>{rows.map(([n, a, b]) => <tr key={n} style={{ borderTop: "2px solid #fff" }}><th style={{ textAlign: "left", font: `400 80px/1 ${serif}`, padding: "44px 0" }}>{n}</th>
        <td>{a[0]} to {a[1]}</td><td style={{ color: b[1] > b[0] ? RED : "#fff" }}>{b[0]} to {b[1]}</td></tr>)}</tbody>
    </table>
    <div style={{ marginTop: 40, font: `500 44px/1.4 ${sans}` }}>Tokens per conversation: {n0(s.matched.all.tokens_per_run[0])} to {n0(s.matched.all.tokens_per_run[1])}</div>
  </AbsoluteFill>;
}

export function Demo() {
  let at = 0;
  const part = (k: keyof typeof PARTS, node: ReactNode) => { const from = at; at += PARTS[k] * 30; return <Sequence key={k} from={from} durationInFrames={PARTS[k] * 30}>{node}</Sequence>; };
  return <AbsoluteFill style={{ background: INK }}>
    {part("ask", <Ask />)}
    {part("film", <FilmPart />)}
    {part("traces", <Traces />)}
    {part("meter", <><Card tone={INK} head={<>Can you trust <em>the meter?</em></>} big={verify?.calls ? `${n0(verify.exact)}/${n0(verify.calls)}` : undefined}
      body={verify?.calls ? <>model calls where every number in Sentry equals the number the provider sent.{blind.length > 0 && <><br /><span style={{ color: RED }}>The blind spot: {blind.join(", ")}, where no tokens arrive.</span></>}</> : "Filled in after verification has run."} />{blind.length > 0 && proof && <Sequence from={330}><Proof each={PARTS.meter * 30 - 330} /></Sequence>}</>)}
    {part("fix", <Fix />)}
    {part("end", <AbsoluteFill style={{ background: RED }}><div style={{ position: "absolute", left: 100, top: 110, color: "#fff", font: `500 48px/1.45 ${sans}` }}>
      {v1 ? `${v1.overall.en.silent_wrong + v1.overall.id.silent_wrong} of ${v1.overall.en.wrong + v1.overall.id.wrong} wrong answers showed no error. The traces did.` : "The same question, in two languages."}<br />token-tariff.vercel.app</div><Giant size={420}>Token <em>Tariff</em></Giant></AbsoluteFill>)}
  </AbsoluteFill>;
}
