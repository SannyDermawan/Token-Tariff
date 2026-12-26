# Method and limitations

**Question.** The same task, asked in English and in Indonesian, to the same agent. What does the second language cost in tokens, waiting time, failed tool calls and wrong answers? And are the numbers Sentry shows the numbers the provider sent?

**Tasks.** 30 pairs in `tasks/tasks.jsonl`: 8 on documents, 10 on fees, 7 on schedules, 5 multi-turn (3 to 4 turns). Answer keys are computed by code from canonical values. Answers are checked by code. No model grades anything.

**Fairness.** Both sides of a pair use the same form: digits against digits, words against words, each in its own convention (`Rp500,000` and `Rp500.000`, `02/15/2027` and `15/02/2027`). Dates in digits always have a day above 12, so each has one possible reading. `tests/test_tasks_and_check.py` enforces this.

**Runs.** Each conversation is one Sentry trace and one Sentry conversation. English and Indonesian versions of a task run back to back, and the language that goes first alternates. Temperature is 0. Only complete pairs are compared. The gap in wrong answers between the languages is tested on the pairs where only one side was wrong (two-sided sign test, `sign_test_p` in `summary.json`). When it is above 0.05, the site and this repo say that the gap could be chance.

**Metrics.** Tokens come from the provider's `usage` object. Latency is the sum of model call times and leaves out waiting for the free quota, which has its own span. A failed tool call is one that returned an error. A misread is a tool call that succeeded on a wrong value, such as `350.000` read as 350. A run is wrong when any requested field in its RESULT line differs from the key.

**Verification.** `agent/tracing.py` reads the HTTP body below both the OpenAI SDK and Sentry. `harness/verify.py` reads the stored spans back from Sentry and compares them call by call.

The probe run repeats a small question in four ways of calling the model: plain, streaming, streaming with usage requested, and `with_raw_response`. In `sentry-sdk` 3.1.0 with the OpenAI integration, the last one produced spans without token counts. This rests on a few calls per mode, and the counts are in `results/verify.json`.

**Slip check.** `agent/slip.py` asks a separate model (`qwen3.8-27b`) to fill in an order slip from the user's words alone, and code compares the slip with the arguments of every successful tool call and with the final answer. A difference marks the span as an error and opens an issue. It is measured in two ways. First, the unchanged v1 agent answered 12 new task pairs (`tasks/fresh.jsonl`) on two models, 48 conversations, with the check running. Second, the 360 recorded conversations are replayed against slips of the same user messages. Every slip and every result is in `results/check/`.

What to know about these numbers:

- The check was built after reading the recorded mistakes, so the replay shows that it covers known mistakes. The new tasks are the fair test, and they are few.
- One rule was added after the new tasks had started to run, and before anyone read their results: an answer given without a single tool result is an error. It came from a question on the live demo. It changes nothing in the 48 new conversations.
- The new pair x08 was set aside after reading the results. Today is a Tuesday in these tasks, so "next Thursday" can mean two dates, and the check and the answer key both take the later one. All four of its runs count as wrong and caught, so leaving it in would flatter the check.
- The one miss on the new tasks (x07) told the user the right time in the text and left the RESULT line empty. The answer check counts that as wrong.
- In the replay, two of the 84 slips never came back usable: the reader's JSON was rejected on both tries. The live check is silent in that case, so the replay is silent too. That is why two of the 21 silent v1 mistakes (both m02) are missed. The two are stored as null in `results/check/slips.jsonl`.
- A false alarm in the replay is usually an agent that did not repeat a document list in the middle of a longer conversation.

**Live demo.** `api/ask.py` runs the same agent and the same check on Vercel, for one question at a time. Visitors share the free quota, so there is a limit per visitor and per hour. After that the page plays recorded runs from `results/`, labelled as recorded.

## Limitations

- The service data is fictional.
- 30 tasks and a small set of models. Groq's free plan allows 100 requests per model per day, so each cell runs once instead of the three repeats first planned. The intervals in `summary.json` come from resampling task pairs, not from repeats.
- The v1 tools are English-first on purpose: they read `350,000`, `350k` and `next Monday`, not `350.000`, `350rb` or `Senin depan`. This mirrors common tool code, and it was written by the author of the benchmark. In the first 131 conversations the models rewrote amounts and dates into plain values before calling a tool, so this parsing was hardly tested.
- The v2 prompt and tool schema were written after reading 131 of the 180 v1 conversations. The other 49 v1 conversations and all of v2 ran later. Both versions use the same 30 tasks, so v2 shows whether the fix works on mistakes that were already seen, not on new tasks.
- Tool, service and document ids are in English for both languages.
- Two of the models share one tokenizer, so their token overhead is expected to be similar.
- Cost figures are estimates from public prices. The runs themselves were free.
- The wording of f08, s06, m05, s02, f10 was corrected on review after the first v1 run: in one the two languages asked for different things, the others read stiffly in Indonesian. Both languages were run again. The replaced runs are in `results/superseded.jsonl`.
