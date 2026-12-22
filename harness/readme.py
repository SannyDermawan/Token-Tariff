"""Write the results block in README.md from results/summary.json."""
import json
import re

from harness.run_matrix import ROOT


def block(s: dict) -> str:
    if not s["versions"]:
        return ("**Results:** no runs yet. This block is filled in from `results/summary.json` by "
                "`python -m harness.readme`.")
    out = [f"**Results** ({s['status']}, {s['runs_done']} conversations, {s['first_run']} to {s['last_run']})", "",
           "| Version | Language | Pairs | Tokens / run | Tool calls failed | Misread calls | Wrong answers |", "|---|---|---|---|---|---|---|"]
    for v, d in s["versions"].items():
        for lang, name in (("en", "English"), ("id", "Bahasa Indonesia")):
            x = d["overall"][lang]
            out.append(f"| {v} | {name} | {d['overall']['pairs']} | {x['tokens_per_run']:,.0f} | {x['tool_failures']} of {x['tool_calls']} "
                       f"| {x['misread_calls']} | {x['wrong']} of {x['runs']} |")
    return "\n".join(out)


def main() -> None:
    p = ROOT / "README.md"
    s = json.loads((ROOT / "results" / "summary.json").read_text())
    t = re.sub(r"(<!-- results:start -->\n).*?(\n<!-- results:end -->)", lambda m: m[1] + block(s) + m[2],
               p.read_text(encoding="utf-8"), flags=re.S)
    p.write_text(t, encoding="utf-8")


if __name__ == "__main__":
    main()
