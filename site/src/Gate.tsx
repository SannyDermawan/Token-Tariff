import { useCallback, useEffect, useState } from "react";
import { Scratch } from "./Scratch.tsx";
import { signed, summary, times, v1 } from "./data.ts";

const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

function Reveal() {
  if (!v1) return (
    <>
      <small>LANGUAGE TAX</small>
      <strong className="word">Not weighed yet</strong>
      <p>The first real runs are not in. This ticket prints the measured number, not a guess.</p>
    </>
  );
  const { en, id, tariff } = v1.overall;
  // A gap that can be chance is not printed as a multiple. The ticket then shows the two counts and the mistakes nobody was warned about.
  if ((tariff.sign_test_p ?? 1) > 0.05) return (
    <>
      <small>LANGUAGE TAX</small>
      <strong className="pairwise">{id.wrong} vs {en.wrong}</strong>
      <p>wrong answers, Indonesian against English. That could be chance.</p>
      <hr />
      <strong className="second">{en.silent_wrong + id.silent_wrong} of {en.wrong + id.wrong}</strong>
      <p>wrong answers showed no error at all</p>
      {summary.status === "partial" && <em>preliminary, {v1.overall.pairs} pairs so far</em>}
    </>
  );
  return (
    <>
      <small>LANGUAGE TAX</small>
      <strong>{times(en.wrong, id.wrong)}</strong>
      <p>wrong answers: {id.wrong} of {id.runs} in Indonesian, {en.wrong} of {en.runs} in English</p>
      <hr />
      <strong className="second">{signed(tariff.tokens_pct)}</strong>
      <p>tokens for the same question</p>
      {summary.status === "partial" && <em>preliminary, {v1.overall.pairs} pairs so far</em>}
    </>
  );
}

export function Gate({ onOpen }: { onOpen: () => void }) {
  const [state, setState] = useState<"shut" | "open" | "leaving">(() => (reduced() ? "open" : "shut"));

  const paint = useCallback((c: CanvasRenderingContext2D, w: number, h: number) => {
    c.globalCompositeOperation = "source-over";
    c.fillStyle = "#FF0005";
    c.fillRect(0, 0, w, h);
    c.textAlign = "center";
    c.fillStyle = "rgba(0,0,0,.2)";
    c.font = `400 ${w * 0.36}px "Instrument Serif", serif`;
    c.fillText("?", w / 2, h * 0.565);
    c.fillStyle = "#fff";
    c.font = `700 ${w * 0.05}px "Inter Variable", sans-serif`;
    c.shadowColor = "rgba(0,0,0,.25)";
    c.shadowBlur = 8;
    c.shadowOffsetY = 3;
    c.fillText("SCRATCH TO SEE", w / 2, h - 66);
    c.fillText("YOUR LANGUAGE TAX", w / 2, h - 66 + w * 0.066);
    c.shadowColor = "transparent";
  }, []);

  const leave = () => {
    setState("leaving");
    setTimeout(onOpen, reduced() ? 0 : 950);
  };
  useEffect(() => {
    if (state !== "open" || reduced()) return;
    const t = setTimeout(leave, 2600); // long enough to read the number
    return () => clearTimeout(t);
  }, [state]);

  return (
    <div className={`gate ${state}`}>
      <div className="marquee" aria-hidden="true">
        <div>{Array.from({ length: 12 }, (_, i) => <span key={i}>SCRATCH</span>)}</div>
      </div>
      <div className="ticket-shadow">
        <div className="ticket perforated">
          <Scratch paint={paint} open={state !== "shut"} onDone={() => setState((s) => (s === "shut" ? "open" : s))} label="Scratch to see your language tax">
            <div className="reveal"><Reveal /></div>
          </Scratch>
        </div>
      </div>
      <button className="skip" onClick={leave}>{state === "shut" ? "Skip" : "Continue"}</button>
    </div>
  );
}
