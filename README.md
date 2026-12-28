<div align="center">
  <img src="docs/readme/icon.svg" alt="Token Tariff" width="84">
  <h1>Token Tariff</h1>
  <p><strong>Green dashboard, wrong answers.</strong></p>
  <p>One AI agent answers the same 30 questions in English and in Indonesian, traced with Sentry. The tokens come out nearly the same. 21 of the 24 wrong answers show no error at all, so this repo adds a check that turns them red.</p>
  <p>
    <a href="https://token-tariff.vercel.app/?skip#try"><strong>Ask the agent live</strong></a>
    &nbsp;|&nbsp;
    <a href="https://dev.to/sannydermawan/green-dashboard-wrong-answers-21-of-my-agents-24-mistakes-showed-no-error-so-i-made-them-red-2ni2"><strong>Article</strong></a>
    &nbsp;|&nbsp;
    <a href="#results"><strong>Results</strong></a>
    &nbsp;|&nbsp;
    <a href="#can-you-trust-the-numbers"><strong>Verification</strong></a>
    &nbsp;|&nbsp;
    <a href="docs/METHOD.md"><strong>Method</strong></a>
    &nbsp;|&nbsp;
    <a href="tasks/tasks.jsonl"><strong>Tasks</strong></a>
    &nbsp;|&nbsp;
    <a href="#try-it-in-two-minutes"><strong>Try it</strong></a>
  </p>
  <p>
    <img alt="Sentry Agent Tracing" src="https://img.shields.io/badge/Sentry-Agent_Tracing-362D59?style=for-the-badge&logo=sentry&logoColor=white">
    <img alt="Python 3.11+" src="https://img.shields.io/badge/Python_3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white">
    <img alt="Groq, 3 open models" src="https://img.shields.io/badge/Groq-3_open_models-1E1E1E?style=for-the-badge">
    <img alt="115 Python tests" src="https://img.shields.io/badge/pytest_114_tests-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white">
    <img alt="React 19" src="https://img.shields.io/badge/React_19-1E1E1E?style=for-the-badge&logo=react&logoColor=61DAFB">
    <img alt="Vite" src="https://img.shields.io/badge/Vite-646CFF?style=for-the-badge&logo=vite&logoColor=white">
    <img alt="Blender" src="https://img.shields.io/badge/Blender-E87D0D?style=for-the-badge&logo=blender&logoColor=white">
    <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge"></a>
  </p>
</div>

<img src="docs/readme/landing.jpg" alt="Token Tariff landing page: a desk in front of a red cloth, with the measured numbers pinned on it" width="100%">

<img src="docs/readme/demo.gif" alt="Walkthrough of the demo site: scratch the ticket, walk back through the hall, read the bill, scratch the second receipt, follow the trace" width="100%">

<!-- glance:start -->
| Wrong answers | No clear difference in tokens | Sentry against the provider |
|---|---|---|
| **10 of 90** in English, **14 of 90** in Indonesian. A gap this small can still be chance. 21 of those 24 show no error in the trace. | +2.9% for the Indonesian side (95% interval -1.3% to +7.8%) | 1116 of 1118 model calls match the provider. The rest used `with_raw_response`, where Sentry gets no tokens |
<!-- glance:end -->

| At a glance | |
|---|---|
| Live demo | [Ask the real agent](https://token-tariff.vercel.app/?skip#try) and see every step. Each question is traced in Sentry. When the free quota is used up, it plays a recorded run and says so |
| Article | [Green dashboard, wrong answers](https://dev.to/sannydermawan/green-dashboard-wrong-answers-21-of-my-agents-24-mistakes-showed-no-error-so-i-made-them-red-2ni2) on DEV |
| Agent | "Loket", a paperwork assistant with three tools over **fictional** office data |
| Models | `gpt-oss-120b`, `gpt-oss-20b`, `qwen3.8-27b` on Groq's free plan, temperature 0 |
| Tracing | `sentry-sdk` 3.1, one Sentry conversation per run, tagged with language, model, prompt version and task |
| Raw data | [`runs.jsonl`](results/runs.jsonl) · [`raw_usage.jsonl`](results/raw_usage.jsonl) · [`sentry_spans.jsonl`](results/sentry_spans.jsonl) · [`summary.json`](results/summary.json) · [`verify.json`](results/verify.json) |
| Built for | [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02) on DEV |

## The story

Two people walk up to the same counter and ask for the same thing.

1. In English: *I need 3 copies of the police clearance certificate. I'm bringing Rp150,000. What's the total and my change?* The agent calls the fee tool with `copies: 3` and answers **Rp120,000, change Rp30,000**. Correct.
2. In Indonesian, the same sentence. The agent calls the same tool and leaves `copies` out. The tool charges for one copy and says `ok`.
3. The agent answers **Rp40,000, change Rp110,000**. The person expects Rp110,000 back and will get Rp30,000.
4. Nothing failed. Sentry shows 0 errors, because there was no error. The mistake is only visible inside the trace, in the arguments of one tool call.

| Asked in English | Asked in Indonesian |
|---|---|
| <img src="results/screens/02-conversation-english.png" alt="Sentry transcript of the English conversation: calc_fee receives cash and copies 3" width="100%"> | <img src="results/screens/03-conversation-indonesian.png" alt="Sentry transcript of the Indonesian conversation: calc_fee receives cash only, copies is missing" width="100%"> |
| `calc_fee` gets `"copies": 3`. | `calc_fee` gets no copies. Errors: 0. |

---

## The problem

- **Agents are tested in English.** Many of the people who use them write in something else.
- **An average hides it.** One accuracy number for all users does not say which users get the wrong answers.
- **The worst mistakes are quiet.** A tool that gets a wrong but valid value returns `ok`, so an error dashboard stays green.
- **Nobody checks the meter.** Teams read tokens and cost from their tracing tool and assume that they match what the provider counted.

## The solution

| Question | How Token Tariff answers it |
|---|---|
| Does the language cost more? | The same task runs in both languages, back to back, on the same agent and model. Only complete pairs are compared |
| Is the comparison fair? | Both sides use the same form: digits against digits, words against words, each in its own convention. A test enforces it |
| Is an answer right? | Answer keys are computed by code and answers are checked by code. No model grades anything |
| Where did it go wrong? | Every conversation is one Sentry trace, so a wrong answer leads to the tool call that caused it |
| Can I trust the numbers? | A probe below the SDK saves the provider's own usage, and each call is compared with the span Sentry stored |
| Can it be fixed? | The fix comes from the traces, then the same tasks run again as v2 |
| Can a quiet mistake turn red? | The slip check compares what the tools used with what the user asked, and marks the span as an error |

## Results

<!-- results:start -->
**Final:** 360 of 360 conversations, 2026-12-22 to 2026-12-25.

| Version | Language | Pairs | Tokens / run | Tool calls failed | Misread calls | Wrong answers | Wrong with no error |
|---|---|---|---|---|---|---|---|
| v1 | English | 90 | 2,032 | 2 of 128 | 5 | **10 of 90** | 9 |
| v1 | Indonesian | 90 | 2,090 | 1 of 130 | 6 | **14 of 90** | 12 |
| v2 | English | 90 | 2,680 | 1 of 131 | 0 | **1 of 90** | 1 |
| v2 | Indonesian | 90 | 2,714 | 2 of 133 | 3 | **4 of 90** | 3 |
<!-- results:end -->

Tokens per run come from the provider's own usage. A misread is a tool call that succeeded on a wrong value. The full numbers per model are in [`summary.md`](results/summary.md) and on the [site](https://token-tariff.vercel.app/?skip#results).

| The dashboard | A mistake that is loud |
|---|---|
| <img src="results/screens/06-overview-final.png" alt="Sentry agents dashboard after all runs: estimated cost $0.333, 543 agent runs, 575 tool calls, and the list of conversations" width="100%"> | <img src="results/screens/04-failed-tool.png" alt="Sentry transcript where calc_fee failed and is marked red" width="100%"> |
| All runs, including the ones that were replaced. One agent run is one user message. | This tool call failed, so Sentry marks it red. Quiet mistakes need the arguments. |

## Turning quiet mistakes red

A tool that never hears about the 3 copies returns `ok`. Nothing inside the tool can know better, so the check looks at the user's words instead.

1. **Read.** A separate model call sees only what the user wrote and fills in an order slip: service, copies, express, date, amounts. It never sees the agent, its tool calls or its answer.
2. **Compare.** Plain code holds the slip against the arguments the tools really used, and the tool results against the final answer. When a value is unclear, it stays silent.
3. **Mark.** On a mismatch the tool span gets the status `error` with `error.type: SilentMismatch`, and an issue opens with what was asked and what was used. The agent is not told, so its behaviour stays the same.

```text
calc_fee did not get what the user asked for: copies
copies: asked 3, got 1
```

<img src="docs/readme/try.jpg" alt="The demo: the user asks for the day after tomorrow, the appointment finder gets today, and the step is red" width="100%">

| The step | The issue |
|---|---|
| <img src="results/screens/09-red-span.png" alt="Sentry timeline: calc_fee gets only the cash, is marked red and has an issue attached, Errors 1" width="100%"> | <img src="results/screens/08-issue.png" alt="Sentry issue page: calc_fee did not get what the user asked for: copies, level error" width="100%"> |
| The user asked for 4 copies ("4 rangkap"). `calc_fee` never got them and is red. | The same mistake as an issue, grouped by tool and by what was lost. |

<!-- check:start -->
| Conversations | Runs | Silent mistakes caught | False alarms on right answers | Replies in the wrong language caught |
|---|---|---|---|---|
| **New tasks**, written after the check | 44 | **5 of 6** | 0 of 38 | 4 of 4 |
| Recorded, v1, replayed | 180 | **19 of 21** | 3 of 156 | 14 of 14 |
| Recorded, v2, replayed | 180 | **4 of 4** | 6 of 175 | 33 of 33 |

One new task is left out of the first row, because "next Thursday" can mean two dates. With it, the row would read 9 of 10.

The check was built after reading the recorded mistakes, so only the first row says something about new ones. For 2 recorded messages the reader gave no usable slip, and the check stayed silent.
<!-- check:end -->

The code is in [`agent/slip.py`](agent/slip.py). The check costs one more model call per message and can misread the user too.

## Can you trust the numbers?

`agent/tracing.py` reads the HTTP body below both the OpenAI SDK and Sentry and stores the provider's `usage` untouched. `harness/verify.py` then reads the spans back from Sentry and compares them one by one.

<!-- verify:start -->
| How the model was called | Calls | Found in Sentry | Input | Output | Total | Model | All fields match |
|---|---|---|---|---|---|---|---|
| Benchmark runs | 1107 | 1107 | 1107 | 1107 | 1107 | 1107 | **1107 of 1107** |
| Plain call | 3 | 3 | 3 | 3 | 3 | 3 | **3 of 3** |
| Streaming | 3 | 3 | 3 | 3 | 3 | 3 | **3 of 3** |
| Streaming, usage requested | 3 | 3 | 3 | 3 | 3 | 3 | **3 of 3** |
| with_raw_response | 2 | 2 | 0 | 0 | 0 | 2 | **0 of 2** |

**One blind spot:** through `with_raw_response` Sentry stores the span without any token count, although the provider sent one.

Tool calls: Sentry and our own log agree in 360 of 360 conversations.
<!-- verify:end -->

<img src="results/screens/07-no-cost.png" alt="Sentry conversation list: the plain and streaming calls show a cost, the call through with_raw_response shows a dash" width="100%">

The same gap in Sentry's own list. The last row went through `with_raw_response`: 0 errors, and a dash where the cost should be.

## How it works

```mermaid
sequenceDiagram
    participant H as Harness
    participant L as Loket (agent)
    participant G as Groq
    participant T as Tools (fictional data)
    participant S as Sentry

    H->>L: task f07, English, then the same task in Indonesian
    L->>G: chat completion
    G-->>L: tool call: calc_fee(...)
    Note over L,G: a probe saves the raw usage from the HTTP body
    L->>T: calc_fee
    T-->>L: ok, or an error
    L->>G: tool result
    G-->>L: answer + RESULT line
    L-->>S: one trace: agent, model and tool spans
    H->>H: check the RESULT line against the key, in code
    H->>S: read the spans back
    H->>H: compare them with the raw usage
```

1. **Run.** `harness/run_matrix.py` goes through tasks × languages × models and stops when the free quota is used up. The next start continues from the same place.
2. **Trace.** Sentry's OpenAI integration records the model calls, because Groq speaks the same protocol. The agent and tool spans come from [`agent/loket.py`](agent/loket.py), and a tool that fails sets its span to `error`.
3. **Check.** The last line of every answer is `RESULT {...}`. Code compares each requested field with the key.
4. **Verify.** Provider usage against Sentry spans, field by field.
5. **Publish.** The summary, this page's tables and the site all read the same result files. No number is typed by hand.

## The fix: v1 to v2

The traces showed tool calls that came back `ok` with something missing. So the second version changes the tools, not the model.

| What | v1 | v2 |
|---|---|---|
| `copies`, `express` | Optional, inside an `options` object | Required and flat, so the model has to state them |
| Tool reply | The total | The total, and what it charged for |
| "The day after tomorrow" | The model works out the date | The model passes the user's words and the tool works it out |
| Prompt ([v1](agent/prompts/v1.md), [v2](agent/prompts/v2.md)) | Answer in the user's language | Also: compare what the tool used with what the user asked |

<!-- fix:start -->
The same conversations in both versions (90 in English, 90 in Indonesian):

| | v1 | v2 |
|---|---|---|
| Wrong answers, English | 10 | 1 |
| Wrong answers, Indonesian | 14 | 4 |
| Asked in English, answered in Indonesian | 14 | 33 |
| Tokens per conversation | 2,061 | 2,697 (+31%) |

20 wrong answers became right and 1 went the other way. But two of the three models now answer English users in Indonesian more often. The numbers in such a reply can be right while the user cannot read it. The longer instructions also cost more tokens.
<!-- fix:end -->

v2 was written after reading 131 of the 180 v1 conversations and runs on the same 30 tasks. It shows whether the fix works on mistakes that were already seen, not on new ones.

## Architecture

```mermaid
flowchart LR
  subgraph Actions["GitHub Actions"]
    M[run_matrix] --> A[Loket agent]
    A --> P[Raw usage probe]
    V[verify] --> R[("results/*.json")]
    M --> R
    P --> R
  end
  A -- chat completions --> G[(Groq)]
  A -- spans --> S[(Sentry)]
  S -- spans read back --> V
  R -- build time --> W[Site on Vercel]
  B[Blender scene in Python] -- 121 frames + depth maps --> W
  U((Visitor)) -- question --> D["api/ask.py on Vercel"]
  D --> L[Loket agent + slip check]
  L --> G
  L -- spans and issues --> S
```

- **Results are files in this repo.** Each benchmark run commits them, and Vercel rebuilds the site from them.
- **The film is made for this project.** [`scene.py`](assets/source/scene.py) builds and renders the scene. The site moves between frames with depth maps in WebGL, so the camera walks smoothly.
- **Keys stay out.** They live in the repository's Actions secrets and are never written to results or logs.

## Try it in two minutes

You need Python 3.11 or newer. The tests need no key, because they run against a local fake provider.

```bash
git clone https://github.com/SannyDermawan/Token-Tariff && cd Token-Tariff
make setup && make test
```

To measure for real, add a free [Groq](https://console.groq.com) key and a free [Sentry](https://sentry.io) project:

```bash
cp .env.example .env     # fill in GROQ_API_KEY and SENTRY_DSN
make run-all             # tests, benchmark, probe, summary, verification
```

On Windows, run `run-all.ps1` with PowerShell. The free plan allows 100 requests a day per model, so a full matrix takes a few days.

The site:

```bash
cd site && npm install && npm run dev
```

## Tests

| Suite | Command | Result |
|---|---|---|
| Parsers, answer keys, fair pairs, tracing, quota, summary, slip check, live demo | `make test` | 115 passed |
| The site shows exactly what the result files say, and only English | `cd site && npm test` | 6 passed |

## Environment

| Variable | Purpose |
|---|---|
| `GROQ_API_KEY` | Model calls |
| `SENTRY_DSN` | Where the traces go |
| `SENTRY_AUTH_TOKEN` | Only for `make verify`, to read spans back. Scope `org:read` |

## Repository structure

| Path | What it is |
|---|---|
| [`agent/`](agent/) | Loket: the tool loop, the three tools, the fictional data, the prompts, the slip check |
| [`api/`](api/) | The live demo: one question to the real agent, with a shared budget for all visitors |
| [`tasks/`](tasks/) | 30 task pairs in English and Indonesian and 12 new ones for the slip check, with answer keys computed by code |
| [`harness/`](harness/) | Matrix runner, answer check, probe, verification, summary |
| [`results/`](results/) | Every run, the raw usage, the spans read back, the summary, the Sentry screenshots |
| [`site/`](site/) | The demo site: React, Vite, WebGL |
| [`video/`](video/) | The demo video in Remotion |
| [`assets/source/`](assets/source/) | The 3D scene, written in Python for Blender |
| [`tests/`](tests/) | 115 tests and the fake provider |

## Limitations and roadmap

**Known limitations** (all of them in [METHOD.md](docs/METHOD.md))

- 30 tasks, one run per cell, three open models. This is a small set, and the intervals are wide.
- The office, its fees and its documents are fictional.
- One language pair so far. The author wrote both the tasks and the tools.
- Cost figures are estimates from public prices. The runs were free.

**Roadmap**

- Your own tasks and languages through one command.
- Thai, Vietnamese and Tagalog as a public benchmark that is refreshed on a schedule.
- The slip check for other agents: the slip fields come from the tool schemas.
- The tariff in CI, with an alert when one language falls behind.

## Business model

Planned, not active. The prices are hypotheses and nobody has paid them yet.

| Plan | Price | For |
|---|---|---|
| Open source | Free | Anyone who wants to run the harness on their own agent |
| Audit | $300 to $1,000 | Startups in Southeast Asia: mistakes by language, the step that failed, the fix |
| Team | $49 a month | The same measurement in CI on every prompt or model change |

## License

MIT, see [LICENSE](LICENSE). Built with [openai-python](https://github.com/openai/openai-python), [sentry-sdk](https://github.com/getsentry/sentry-python), Groq, React, Vite, [Lenis](https://github.com/darkroomengineering/lenis), Blender, Remotion and Claude Code. Fonts: Instrument Serif, Inter, TASA Orbiter, Archivo and JetBrains Mono, all under the SIL Open Font License. All images and 3D models are made for this project.
