// The demo video, 165 seconds. Every number is read from ../../results. The voice is added on top afterwards.
import type { CSSProperties, ReactNode } from "react";
import { AbsoluteFill, Easing, Img, interpolate, Sequence, staticFile, useCurrentFrame } from "remotion";
import summary from "../../results/summary.json";

const RED = "#FF0005", BONE = "#F4ECE0", INK = "#0B0B0B";
const serif = '"Instrument Serif"', sans = '"Inter Variable"', mono = '"JetBrains Mono Variable"';
const PARTS = { ask: 20, film: 30, traces: 50, meter: 20, fix: 30, end: 15 };
export const SECONDS = Object.values(PARTS).reduce((a, b) => a + b, 0);

type S = any;
const s = summary as S, v1 = s.versions?.v1, v2 = s.versions?.v2, show = v1?.showcase;
const verifyCtx = (require as any).context("../../results", false, /^\.\/verify\.json$/);
const verify: S = verifyCtx.keys().length ? verifyCtx(verifyCtx.keys()[0]) : null;
const shotCtx = (require as any).context("../../results", true, /screens\/.*\.(png|jpg|webp)$/);
const shots: string[] = shotCtx.keys().sort().map((k: string) => shotCtx(k));
const capCtx = (require as any).context("../../results", true, /screens\/captions\.json$/);
const caps: Record<string, string> = capCtx.keys().length ? capCtx(capCtx.keys()[0]) : {};
const names: string[] = shotCtx.keys().sort().map((k: string) => k.split("/").pop()!);

const ease = (f: number, a: number, b: number, from = 0, to = 1) =>
  interpolate(f, [a, b], [from, to], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
const n0 = (x: number) => Math.round(x).toLocaleString("en-US");
const pct = (x: number) => `${x > 0 ? "+" : ""}${x.toFixed(Math.abs(x) >= 10 ? 0 : 1)}%`;

const Giant = ({ children, at = 0, size = 250 }: { children: ReactNode; at?: number; size?: number }) => {
  const f = useCurrentFrame();
  return <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, overflow: "hidden", textAlign: "center", color: BONE, font: `400 ${size}px/.95 ${serif}`, letterSpacing: "-.035em", whiteSpace: "nowrap" }}>
    <div style={{ transform: `translateY(${ease(f, at, at + 20, 105, 0)}%)`, paddingBottom: 18 }}>{children}</div>
  </div>;
};

function Ask() {
  const f = useCurrentFrame();
  const q = show ? [show.en.question[0], show.id.question[0]] : ["How much is a passport renewal? I have Rp500,000. How much change will I get?", "Biaya perpanjang paspor berapa? Saya bawa uang Rp500.000. Kembaliannya berapa?"];
  const col = (i: number): CSSProperties => ({ flex: 1, padding: "120px 90px", color: i ? "#fff" : BONE, background: i ? RED : INK });
  return <AbsoluteFill style={{ flexDirection: "row" }}>
    {["English", "Bahasa Indonesia"].map((h, i) => {
      const t = q[i], shown = Math.floor(ease(f, 25 + i * 90, 95 + i * 90) * t.length), side = show?.[i ? "id" : "en"];
      return <div key={h} style={col(i)}>
        <div style={{ font: `400 84px/1 ${serif}` }}>{h}</div>
        <div style={{ font: `500 46px/1.35 ${sans}`, marginTop: 60, minHeight: 260 }}>{t.slice(0, shown)}</div>
        {side && <div style={{ opacity: ease(f, 260, 290), font: `600 170px/1 ${mono}`, letterSpacing: "-.07em", marginTop: 60 }}>
          {n0(ease(f, 260, 380) * side.tokens)}<div style={{ font: `500 34px/1.4 ${sans}`, letterSpacing: 0, marginTop: 16 }}>tokens for this one question</div></div>}
      </div>;
    })}
  </AbsoluteFill>;
}

const TITLES: [string, string][] = [["The Bahasa", "Tax"], ["The", "Question"], ["The", "Watcher"], ["The", "Sixty"], ["The", "Receipt"], ["The", "Tariff"]];
function FilmPart() {
  const f = useCurrentFrame(), total = PARTS.film * 30;
  const x = interpolate(f, [60, total - 60], [0, 120], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const i = Math.min(119, Math.floor(x)), u = x - i, pic = (n: number) => staticFile(`film/${String(n).padStart(4, "0")}.webp`);
  const ch = Math.min(5, Math.floor(x / 24 + 0.5));
  const start = ch === 0 ? 0 : 60 + ((ch - 0.5) * 24 / 120) * (total - 120);
  return <AbsoluteFill style={{ background: RED }}>
    <Img src={pic(i + 1)} style={{ position: "absolute", width: "100%", height: "100%" }} />
    <Img src={pic(i)} style={{ position: "absolute", width: "100%", height: "100%", opacity: 1 - u }} />
    <Sequence key={ch} from={Math.round(start)} layout="none"><Giant size={ch ? 320 : 330}>{TITLES[ch][0]} <em>{TITLES[ch][1]}</em></Giant></Sequence>
  </AbsoluteFill>;
}

function Traces() {
  const f = useCurrentFrame();
  if (!shots.length) return <Card tone={INK} head="Traces" body="Sentry screenshots are placed here after the first real runs." />;
  const each = (PARTS.traces * 30) / shots.length, i = Math.min(shots.length - 1, Math.floor(f / each)), t = f - i * each;
  return <AbsoluteFill style={{ background: INK, padding: "70px 90px", color: BONE }}>
    <div style={{ flex: 1, overflow: "hidden", border: "1px solid #fff8", opacity: ease(t, 0, 12) }}>
      <Img src={shots[i]} style={{ width: "100%", height: "100%", objectFit: "contain", transform: `scale(${interpolate(t, [0, each], [1, 1.05])})` }} />
    </div>
    <div style={{ font: `500 38px/1.3 ${sans}`, marginTop: 34 }}>{caps[names[i]] ?? ""}</div>
  </AbsoluteFill>;
}

const Card = ({ tone, head, big, body }: { tone: string; head: ReactNode; big?: string; body: ReactNode }) => {
  const f = useCurrentFrame();
  return <AbsoluteFill style={{ background: tone, color: BONE, padding: "110px 100px" }}>
    <div style={{ font: `400 150px/1 ${serif}`, letterSpacing: "-.025em" }}>{head}</div>
    {big && <div style={{ font: `600 250px/1 ${mono}`, letterSpacing: "-.07em", marginTop: 90, opacity: ease(f, 20, 45) }}>{big}</div>}
    <div style={{ font: `500 44px/1.4 ${sans}`, marginTop: 50, maxWidth: 1400, opacity: ease(f, 45, 70) }}>{body}</div>
  </AbsoluteFill>;
};

function Fix() {
  if (!v1 || !v2) return <Card tone={RED} head={<>Before and <em>after</em></>} body="Filled in after both versions have run." />;
  const rows = (["en", "id"] as const).map((l) => [l === "en" ? "English" : "Bahasa", v1.overall[l], v2.overall[l]] as const);
  return <AbsoluteFill style={{ background: RED, color: "#fff", padding: "110px 100px" }}>
    <div style={{ font: `400 150px/1 ${serif}`, color: BONE }}>Before and <em>after</em></div>
    <table style={{ marginTop: 90, width: "100%", borderCollapse: "collapse", font: `600 54px/1 ${mono}`, letterSpacing: "-.04em" }}>
      <thead style={{ font: `500 34px/1 ${sans}`, letterSpacing: 0 }}><tr>{["", "Tokens / run", "Tool calls failed", "Wrong answers"].map((h) => <th key={h} style={{ textAlign: "left", paddingBottom: 30 }}>{h}</th>)}</tr></thead>
      <tbody>{rows.map(([n, a, b]) => <tr key={n} style={{ borderTop: "2px solid #fff" }}><th style={{ textAlign: "left", font: `400 80px/1 ${serif}`, padding: "44px 0" }}>{n}</th>
        <td>{n0(a.tokens_per_run)} to {n0(b.tokens_per_run)}</td><td>{a.tool_failures} to {b.tool_failures}</td><td>{a.wrong} to {b.wrong}</td></tr>)}</tbody>
    </table>
  </AbsoluteFill>;
}

export function Demo() {
  let at = 0;
  const part = (k: keyof typeof PARTS, node: ReactNode) => { const from = at; at += PARTS[k] * 30; return <Sequence key={k} from={from} durationInFrames={PARTS[k] * 30}>{node}</Sequence>; };
  return <AbsoluteFill style={{ background: INK }}>
    {part("ask", <Ask />)}
    {part("film", <FilmPart />)}
    {part("traces", <Traces />)}
    {part("meter", <Card tone={INK} head={<>Can you trust <em>the meter?</em></>} big={verify?.calls ? `${n0(verify.exact)} / ${n0(verify.calls)}` : undefined}
      body={verify?.calls ? "model calls where every number in Sentry equals the number the provider sent." : "Filled in after verification has run."} />)}
    {part("fix", <Fix />)}
    {part("end", <AbsoluteFill style={{ background: RED }}><div style={{ position: "absolute", left: 100, top: 110, color: "#fff", font: `500 48px/1.45 ${sans}` }}>
      {v1 ? `${pct(v1.overall.tariff.tokens_pct)} tokens for the same question in Bahasa Indonesia.` : "The same question, in two languages."}<br />token-tariff.vercel.app</div><Giant size={420}>Token <em>Tariff</em></Giant></AbsoluteFill>)}
  </AbsoluteFill>;
}
