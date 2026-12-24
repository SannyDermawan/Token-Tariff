"""Write the number blocks in README.md from results/summary.json and results/verify.json."""
import json
import re

from harness.run_matrix import ROOT

MODE = {"matrix": "Benchmark runs", "plain": "Plain call", "stream": "Streaming",
        "stream_include_usage": "Streaming, usage requested", "with_raw_response": "with_raw_response"}


def block(s: dict) -> str:
    if not s["versions"]:
        return ("**No runs yet.** This block is filled in from `results/summary.json` by "
                "`python -m harness.readme`.")
    head = "Final" if s["status"] == "complete" else "Preliminary"
    out = [f"**{head}:** {s['runs_done']} of {s['runs_planned']} conversations, {s['first_run']} to {s['last_run']}.", "",
           "| Version | Language | Pairs | Tokens / run | Tool calls failed | Misread calls | Wrong answers | Wrong with no error |",
           "|---|---|---|---|---|---|---|---|"]
    for v, d in s["versions"].items():
        for lang, name in (("en", "English"), ("id", "Indonesian")):
            x = d["overall"][lang]
            out.append(f"| {v} | {name} | {d['overall']['pairs']} | {x['tokens_per_run']:,.0f} | {x['tool_failures']} of {x['tool_calls']} "
                       f"| {x['misread_calls']} | **{x['wrong']} of {x['runs']}** | {x['silent_wrong']} |")
    return "\n".join(out)


def glance(s: dict, v: dict | None) -> str:
    """The three facts at the top, from the first version, which has no fix in it."""
    if "v1" not in s["versions"]:
        return ""
    d = s["versions"]["v1"]["overall"]
    en, i, t = d["en"], d["id"], d["tariff"]
    ci = t.get("tokens_pct_ci95")
    note = "" if s["status"] == "complete" else f" Preliminary, {d['pairs']} pairs."
    same = "No clear difference in tokens" if ci and ci[0] < 0 < ci[1] else "The token tariff"
    span = f" (95% interval {ci[0]:+.1f}% to {ci[1]:+.1f}%)" if ci else ""
    checked = f"{v['exact']} of {v['calls']} model calls match the provider on every field" if v and v.get("calls") else "Not run yet"
    return "\n".join([
        f"| Wrong answers | {same} | Sentry against the provider |", "|---|---|---|",
        f"| **{en['wrong']} of {en['runs']}** in English, **{i['wrong']} of {i['runs']}** in Indonesian. "
        f"{i['silent_wrong']} of those {i['wrong']} raised no error at all.{note} "
        f"| {t['tokens_pct']:+.1f}% for the Indonesian side{span} | {checked} |"])


def fix_block(s: dict) -> str:
    """Before and after on the same conversations, with what got worse as well."""
    m = s.get("matched")
    if not m:
        return "The comparison appears here after v2 has run."
    out = [f"The same conversations in both versions ({m['en']['runs']} in English, {m['id']['runs']} in Indonesian so far):" if s["status"] != "complete"
           else f"The same conversations in both versions ({m['en']['runs']} in English, {m['id']['runs']} in Indonesian):", "",
           "| | v1 | v2 |", "|---|---|---|"]
    for lang, name in (("en", "English"), ("id", "Indonesian")):
        out.append(f"| Wrong answers, {name} | {m[lang]['wrong'][0]} | {m[lang]['wrong'][1]} |")
    a, b = m["en"]["slips"]
    out.append(f"| Asked in English, answered in Indonesian | {a} | {b} |")
    if b > a:
        out += ["", "The answers got better and the language of the replies got worse. The numbers in a reply can be right while the user cannot read it."]
    return "\n".join(out)


def verify_block(v: dict | None) -> str:
    if not v or not v.get("calls"):
        return "The comparison runs after the first real calls are in Sentry."
    f = [("gen_ai.usage.input_tokens", "Input"), ("gen_ai.usage.output_tokens", "Output"),
         ("gen_ai.usage.total_tokens", "Total"), ("gen_ai.response.model", "Model")]
    out = ["| How the model was called | Calls | Found in Sentry | " + " | ".join(n for _, n in f) + " | All fields match |",
           "|---" * (len(f) + 4) + "|"]
    for k, g in v["groups"].items():
        cells = " | ".join(f"{g['fields'].get(x, {}).get('match', 0)}" for x, _ in f)
        out.append(f"| {MODE.get(k, k)} | {g['calls']} | {g['found']} | {cells} | **{g['exact']} of {g['calls']}** |")
    if v.get("tools"):
        out += ["", f"Tool calls: Sentry and our own log agree in {v['tools']['calls_match']} of {v['tools']['conversations']} conversations."]
    return "\n".join(out)


def fill(text: str, name: str, body: str) -> str:
    return re.sub(rf"(<!-- {name}:start -->\n).*?(<!-- {name}:end -->)", lambda m: m[1] + body + "\n" + m[2], text, flags=re.S)


def main() -> None:
    p, res = ROOT / "README.md", ROOT / "results"
    s = json.loads((res / "summary.json").read_text())
    v = json.loads((res / "verify.json").read_text()) if (res / "verify.json").exists() else None
    t = p.read_text(encoding="utf-8")
    for name, body in (("glance", glance(s, v)), ("results", block(s)), ("verify", verify_block(v)), ("fix", fix_block(s))):
        t = fill(t, name, body)
    p.write_text(t, encoding="utf-8")


if __name__ == "__main__":
    main()
