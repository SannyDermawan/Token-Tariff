# Token Tariff

**Green dashboard, wrong answers: a check that turns an AI agent's silent mistakes red in Sentry.**

One AI agent answers the same 30 questions in English and in Indonesian, and Sentry traces every step. The tokens come out nearly the same. But 24 of the first 180 answers are wrong, and 21 of those show no error anywhere in the trace. In most of them, a tool said `ok` to a request the user never made. Token Tariff finds those mistakes by comparing what the tools used with what the user said, marks the step as an error in Sentry, and opens an issue.

**Live demo:** [ask the real agent](https://token-tariff.vercel.app/?skip#try) · **Article:** [on DEV](https://dev.to/sannydermawan/green-dashboard-wrong-answers-21-of-my-agents-24-mistakes-showed-no-error-so-i-made-them-red-2ni2) · **Proof:** [in Sentry](#proof-in-sentry) · [**For judges**](#for-judges)

[![Tests](https://github.com/SannyDermawan/Token-Tariff/actions/workflows/tests.yml/badge.svg)](https://github.com/SannyDermawan/Token-Tariff/actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE) ![Tracing: Sentry](https://img.shields.io/badge/tracing-Sentry-362D59) ![Models: Groq](https://img.shields.io/badge/models-3_open_models_on_Groq-1E1E1E)

[<img src="docs/readme/landing.jpg" alt="Token Tariff landing page: a desk in front of a red cloth, with the measured numbers pinned on it" width="100%">](https://token-tariff.vercel.app)

Built for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02) on DEV. The city office, its fees and its documents are fictional. The runs, the traces and the numbers are real.

## At a glance

| | |
|---|---|
| **What it is** | An agent, a benchmark in two languages, and a check that makes silent mistakes visible. [See how 3 copies got lost](#3-copies-asked-1-copy-charged-0-errors) |
| **Who it is for** | Teams whose users do not write in English, and anyone who trusts a green dashboard. [The problem](#the-problem) |
| **What is new** | The check reads the user's words, not the tool's reply, so it can see what the tool cannot. [How it works](#the-slip-check) |
| **See it work** | [Open the demo](https://token-tariff.vercel.app/?skip#try) and press **Ask**. [One minute, no sign-up](#try-it-in-one-minute) |
| **Proof** | [Screenshots from Sentry](#proof-in-sentry), [1,116 of 1,118 calls](#can-you-trust-the-numbers) checked against the provider, and [every raw result](results/) |
| **Run it yourself** | `make setup && make test`. [No key needed for the tests](#how-to-run) |
| **Not proven yet** | Small task set, one run each, one language pair. [Every limit](#limits) |

## 3 copies asked, 1 copy charged, 0 errors

Two people walk up to the same counter and ask for the same thing: *I need 3 copies of the police clearance certificate. I'm bringing Rp150,000. What's the total and my change?*

1. **In English**, the agent calls the fee tool with `copies: 3`. It answers Rp120,000, change Rp30,000. Correct.
2. **In Indonesian**, it calls the same tool and leaves `copies` out. The tool charges for one copy and says `ok`.
3. **The answer is wrong.** Rp40,000, change Rp110,000. The person will get Rp30,000 back.
4. **Sentry shows 0 errors**, because no step failed. The mistake sits in the arguments of one tool call.

| Asked in English | Asked in Indonesian |
|---|---|
| <img src="results/screens/02-conversation-english.png" alt="Sentry transcript of the English conversation: calc_fee receives cash and copies 3" width="100%"> | <img src="results/screens/03-conversation-indonesian.png" alt="Sentry transcript of the Indonesian conversation: calc_fee receives cash only, copies is missing" width="100%"> |
| `calc_fee` gets `"copies": 3`. | `calc_fee` gets no copies. Errors: 0. |

**It is not only Indonesian.** Two of the models lost the word "express" in a question about a business permit, and only in English.

**With the slip check, the same kind of mistake is red.** [See it in Sentry](#proof-in-sentry), or [try it yourself](#try-it-in-one-minute).

## For judges

| What you may look for | What to check | Where |
|---|---|---|
| **Meaningful use of tracing** | Every run is one Sentry conversation. The traces led to the finding, to the fix, and to a check that writes errors back into Sentry | [Proof](#proof-in-sentry), [`agent/slip.py`](agent/slip.py), [`agent/loket.py`](agent/loket.py) |
| **Clear explanation of the traces** | One question, step by step, from the user's words to the argument that went missing | [The story](#3-copies-asked-1-copy-charged-0-errors), [the article](https://dev.to/sannydermawan/green-dashboard-wrong-answers-21-of-my-agents-24-mistakes-showed-no-error-so-i-made-them-red-2ni2) |
| **Originality** | The error is found from the user's words, not from the tool's reply. And the meter itself was checked, which turned up a blind spot | [The slip check](#the-slip-check), [the blind spot](#can-you-trust-the-numbers) |
| **A working demo** | The real agent on real models. Every question is traced in Sentry | [Live demo](https://token-tariff.vercel.app/?skip#try), [the steps](#try-it-in-one-minute) |

## Proof in Sentry

| The step | The issue |
|---|---|
| <img src="results/screens/09-red-span.png" alt="Sentry timeline: calc_fee gets only the cash, is marked red and has an issue attached, Errors 1" width="100%"> | <img src="results/screens/08-issue.png" alt="Sentry issue page: calc_fee did not get what the user asked for: copies, level error" width="100%"> |
| The user asked for 4 copies ("4 rangkap"). `calc_fee` never got them and is red. | The same mistake as an issue, grouped by tool and by what was lost. |

All 13 errors that the check marked in the new conversations arrived in Sentry. [`harness/red.py`](harness/red.py) read them back: [`in_sentry.json`](results/check/in_sentry.json).

<details>
<summary><b>The whole experiment, and a mistake that is loud</b></summary>

| The dashboard | A tool call that failed |
|---|---|
| <img src="results/screens/06-overview-final.png" alt="Sentry agents dashboard after all runs: estimated cost $0.333, 543 agent runs, 575 tool calls, and the list of conversations" width="100%"> | <img src="results/screens/04-failed-tool.png" alt="Sentry transcript where calc_fee failed and is marked red" width="100%"> |
| All runs, including the ones that were replaced. One agent run is one user message. | Sentry marks this one red by itself. Quiet mistakes need the arguments. |

</details>

## What it found

<!-- glance:start -->
| Wrong answers | No clear difference in tokens | Sentry against the provider |
|---|---|---|
| **10 of 90** in English, **14 of 90** in Indonesian. A gap this small can still be chance. 21 of those 24 show no error in the trace. | +2.9% for the Indonesian side (95% interval -1.3% to +7.8%) | 1116 of 1118 model calls match the provider. The rest used `with_raw_response`, where Sentry gets no tokens |
<!-- glance:end -->

## Try it in one minute

1. Open [the demo](https://token-tariff.vercel.app/?skip#try). **Day after tomorrow, Indonesian** is already picked.
2. Press **Ask**. Every step of the real agent appears on the right.
3. The appointment finder gets today's date instead of the day after tomorrow, and turns red. The models are not fully predictable, so now and then it gets it right.
4. Switch to **After the fix**, or type your own question, and ask again.

The demo runs on a free plan of 100 requests a day per model. When that is used up, it plays a recorded run and says so.

<img src="docs/readme/try.jpg" alt="The demo: the user asks for the day after tomorrow, the appointment finder gets today, and the step is red" width="100%">

<details>
<summary><b>A walk through the whole site</b></summary>

<img src="docs/readme/demo.gif" alt="Walkthrough of the demo site: scratch the ticket, walk back through the hall, read the bill, scratch the second receipt, follow the trace" width="100%">

</details>

## The problem

- **Agents are tested in English.** Many of the people who use them write in something else.
- **An average hides it.** One accuracy number for all users does not say which users get the wrong answers.
- **The worst mistakes are quiet.** A tool that gets a wrong but valid value returns `ok`, so an error dashboard stays green.
- **Nobody checks the meter.** Teams read tokens and cost from their tracing tool and assume that they match what the provider counted.

## The slip check

A tool that never hears about the 3 copies cannot know that something is missing. The user's message does. So the check starts there.

1. **Read.** A separate model call sees only what the user wrote and fills in an order slip: service, copies, express, date, amounts. It never sees the agent, its tool calls or its answer.
2. **Compare.** Plain code holds the slip against the arguments the tools really used, and the tool results against the final answer. When a value is unclear, it stays silent.
3. **Mark.** On a mismatch the step gets the status `error` with `error.type: SilentMismatch`, and an issue opens. The agent is not told, so its behaviour stays the same.

```text
calc_fee did not get what the user asked for: copies
copies: asked 3, got 1
```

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

## The benchmark

Same tasks, same agent, same models, two languages. Only complete pairs are compared.

<!-- results:start -->
**Final:** 360 of 360 conversations, 2026-12-22 to 2026-12-25.

| Version | Language | Pairs | Tokens / run | Tool calls failed | Misread calls | Wrong answers | Wrong with no error |
|---|---|---|---|---|---|---|---|
| v1 | English | 90 | 2,032 | 2 of 128 | 5 | **10 of 90** | 9 |
| v1 | Indonesian | 90 | 2,090 | 1 of 130 | 6 | **14 of 90** | 12 |
| v2 | English | 90 | 2,680 | 1 of 131 | 0 | **1 of 90** | 1 |
| v2 | Indonesian | 90 | 2,714 | 2 of 133 | 3 | **4 of 90** | 3 |
<!-- results:end -->

Tokens per run come from the provider's own usage. A misread is a tool call that succeeded on a wrong value. The full numbers per model are in [`summary.md`](results/summary.md).

<details>
<summary><b>How the comparison stays fair</b></summary>

| Question | Answer |
|---|---|
| Is the comparison fair? | Both sides use the same form: digits against digits, words against words, each in its own convention. A test enforces it |
| Is an answer right? | Answer keys are computed by code and answers are checked by code. No model grades anything |
| Where did it go wrong? | Every conversation is one Sentry trace, so a wrong answer leads to the tool call that caused it |
| Is a gap real? | The gap between the languages is tested, and when it could be chance, this page says so |

</details>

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

## How it works

The agent is called Loket, after the counter window at a public office. It has three tools and runs in a plain loop, with no framework, on `gpt-oss-120b`, `gpt-oss-20b` and `qwen3.8-27b`.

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

- **Results are files in this repo.** Each benchmark run commits them, and Vercel rebuilds the site from them. No number is typed by hand.
- **Keys stay out.** They live in GitHub Actions and Vercel and are never written to results or logs.
- **The film is made for this project.** [`scene.py`](assets/source/scene.py) builds and renders the scene in Blender. The site moves between frames with depth maps in WebGL.

<details>
<summary><b>One benchmark run, step by step</b></summary>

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
2. **Trace.** Sentry's OpenAI integration records the model calls, because Groq speaks the same protocol. The agent and tool spans come from [`agent/loket.py`](agent/loket.py).
3. **Check.** The last line of every answer is `RESULT {...}`. Code compares each requested field with the key.
4. **Verify.** Provider usage against Sentry spans, field by field.

</details>

## How Sentry is used

| Part of Sentry | What Token Tariff does with it | Code |
|---|---|---|
| OpenAI integration | Records every model call with tokens, input and output | [`agent/tracing.py`](agent/tracing.py) |
| Agent and tool spans | One span per agent turn and per tool call, with arguments and result | [`agent/loket.py`](agent/loket.py) |
| Conversations | One per run, with the language as its user, so both sides of a pair can be opened next to each other | [`agent/loket.py`](agent/loket.py) |
| Span status and attributes | A silent mismatch becomes `error`, with what was asked and what was used | [`agent/slip.py`](agent/slip.py) |
| Issues | One per tool and lost field, so an alert can watch it | [`agent/slip.py`](agent/slip.py) |
| Explore API | Reads the spans back to check tokens and to confirm that the errors arrived | [`harness/verify.py`](harness/verify.py), [`harness/red.py`](harness/red.py) |

## How to run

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

On Windows, run `run-all.ps1` with PowerShell. The free plan allows 100 requests a day per model, so a full matrix takes a few days. The site runs with `cd site && npm install && npm run dev`.

<details>
<summary><b>Environment variables</b></summary>

| Variable | Purpose |
|---|---|
| `GROQ_API_KEY` | Model calls |
| `SENTRY_DSN` | Where the traces go |
| `SENTRY_AUTH_TOKEN` | Only to read spans back. Scope `org:read` |

</details>

## Limits

All of them are in [METHOD.md](docs/METHOD.md).

- **Small.** 30 tasks, one run per cell, three open models. The intervals are wide.
- **The check has met few new mistakes.** 12 new task pairs gave 6 wrong answers that count.
- **Fictional office.** The author wrote both the tasks and the tools.
- **One language pair so far.**
- **Estimated cost.** The figures come from public prices. The runs were free.

## Tests

| Command | What it covers | Result |
|---|---|---|
| `make test` | Parsers, answer keys, fair pairs, tracing, quota, summary, slip check, live demo | 115 passed |
| `cd site && npm test` | The site shows exactly what the result files say, and only English | 6 passed |

## Business model and roadmap

Planned, not active. The prices are hypotheses and nobody has paid them yet.

| Plan | Price | For |
|---|---|---|
| Open source | Free | Anyone who wants to run the harness on their own agent |
| Audit | $300 to $1,000 | Startups in Southeast Asia: mistakes by language, the step that failed, the fix |
| Team | $49 a month | The same measurement in CI on every prompt or model change |

1. **Next:** your own tasks and languages through one command, and the slip check for other agents, with the slip fields taken from the tool schemas.
2. **Then:** Thai, Vietnamese and Tagalog as a public benchmark.
3. **Later:** the measurement in CI, with an alert when one language falls behind.

## Tech stack and layout

Python with the OpenAI SDK and `sentry-sdk` 3.1 for the agent. React 19, Vite and WebGL for the site, on Vercel. Blender for the film. Pytest and Node's test runner for the tests.

```
agent       Loket: the tool loop, the three tools, the fictional data, the prompts, the slip check
api         the live demo: one question to the real agent, with a shared budget for all visitors
tasks       30 task pairs, 12 new ones for the slip check, answer keys computed by code
harness     benchmark runner, answer check, probe, verification, summary
results     every run, the raw usage, the spans read back, the Sentry screenshots
site        the site
video       a demo video in Remotion, in progress
assets      the 3D scene, written in Python for Blender
tests       the tests and the fake provider
```

**Where to start reading:** [`agent/slip.py`](agent/slip.py), then [`agent/loket.py`](agent/loket.py), then [`docs/METHOD.md`](docs/METHOD.md).

## Credits and license

MIT, see [LICENSE](LICENSE). Built with [openai-python](https://github.com/openai/openai-python), [sentry-sdk](https://github.com/getsentry/sentry-python), Groq, React, Vite, [Lenis](https://github.com/darkroomengineering/lenis), Blender, Remotion and Claude Code. Fonts: Instrument Serif, Inter, TASA Orbiter, Archivo and JetBrains Mono, all under the SIL Open Font License. All images and 3D models are made for this project.
