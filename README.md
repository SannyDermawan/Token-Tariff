# Token Tariff

If someone asks an AI agent a question in Bahasa Indonesia, what extra "tariff" do they pay compared with someone who asks the same thing in English? Here the tariff means tokens, waiting time, failed tool calls and wrong answers. And a second question: are the numbers Sentry records the numbers the model provider sent?

Built for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02) on DEV.

<!-- results:start -->
**Results** (partial, 131 conversations, 2026-12-22 to 2026-12-22)

| Version | Language | Pairs | Tokens / run | Tool calls failed | Misread calls | Wrong answers |
|---|---|---|---|---|---|---|
| v1 | English | 65 | 1,424 | 2 of 73 | 1 | 5 of 65 |
| v1 | Bahasa Indonesia | 65 | 1,403 | 0 of 72 | 3 | 11 of 65 |
<!-- results:end -->

## What is in here

| Path | What it does |
|---|---|
| `agent/` | "Loket", a paperwork assistant: a plain tool loop on the OpenAI SDK, pointed at Groq. Three tools over **fictional** data |
| `tasks/` | 30 task pairs in English and Indonesian, with answer keys computed by code |
| `harness/` | Runs the matrix, probes raw usage, compares it with Sentry, writes the summary |
| `results/` | `runs.jsonl`, `raw_usage.jsonl`, `summary.json`, `verify.json` |
| `site/` | The demo site (Vite, React). It reads its numbers from `results/` at build time |
| `assets/source/` | The 3D scene, written in Python for Blender |
| `tests/` | Parsers, answer checker, tracing, quota handling, summary. They run against a local fake provider |

## Run it yourself

You need Python 3.11 or newer, a free [Groq](https://console.groq.com) key and a free [Sentry](https://sentry.io) project.

```bash
cp .env.example .env     # fill in GROQ_API_KEY and SENTRY_DSN
make run-all             # tests, benchmark, probe, summary, verification
```

On Windows, run `run-all.ps1` with PowerShell.

Groq's free plan allows 100 requests a day per model, so a full matrix takes a few days. The harness stops when the quota runs out and continues from the same place next time. `.github/workflows/benchmark.yml` does this every two hours, using the repository's Actions secrets.

`SENTRY_AUTH_TOKEN` (scope `org:read`) is only needed for `make verify`, which reads the spans back from Sentry.

## How the tracing works

- Model calls are captured by Sentry's OpenAI integration. Groq speaks the same protocol, so nothing else is needed.
- The agent span and the tool spans are created in `agent/loket.py`. A tool that fails sets its span status to `error`.
- Every conversation has its own `gen_ai.conversation.id`, a user (`en-speaker` or `id-speaker`), and `lang`, `model`, `prompt_version` and `task_id` on every span.
- `agent/tracing.py` reads the HTTP body below the SDK and saves the provider's own `usage`. `harness/verify.py` compares it with what Sentry stored, span by span.

## Tests

```bash
make test
```

## Method and limitations

See [docs/METHOD.md](docs/METHOD.md). In short: fictional service data, 30 tasks, English-first tools in the first version by design, one run per cell because of the free quota, and cost figures that are estimates.

## Who it is for

Teams whose agents serve people who do not write in English. The plan, with prices that are hypotheses:

- **Open source, free:** the harness, run on your own tasks and languages.
- **Audit, about $300 to $1,000:** a tariff report per language for startups in Southeast Asia, with the tools that break on local formats.
- **Team, about $49 a month:** the same measurement in CI on every prompt or model change.

Going to market starts with the DEV article, then Indonesian developer communities, then Thai, Vietnamese and Tagalog as a public benchmark.

## Built with

Python, [openai-python](https://github.com/openai/openai-python), [sentry-sdk](https://github.com/getsentry/sentry-python), Groq, React, Vite, [Lenis](https://github.com/darkroomengineering/lenis), Blender (scene and renders), Remotion (video) and Claude Code. Fonts: Instrument Serif, Inter, TASA Orbiter, Archivo and JetBrains Mono, all under the SIL Open Font License. All images and 3D models are made for this project.

## License

MIT, see [LICENSE](LICENSE).
