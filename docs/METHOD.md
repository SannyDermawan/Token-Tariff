# Method and limitations

**Question.** The same task, asked in English and in Bahasa Indonesia, to the same agent. What does the second language cost in tokens, waiting time, failed tool calls and wrong answers? And are the numbers Sentry shows the numbers the provider sent?

**Tasks.** 30 pairs in `tasks/tasks.jsonl`: 8 on documents, 10 on fees, 7 on schedules, 5 multi-turn (3 to 4 turns). Answer keys are computed by code from canonical values. Answers are checked by code. No model grades anything.

**Fairness.** Both sides of a pair use the same form: digits against digits, words against words, each in its own convention (`Rp500,000` and `Rp500.000`, `02/15/2027` and `15/02/2027`). Dates in digits always have a day above 12, so each has one possible reading. `tests/test_tasks_and_check.py` enforces this.

**Runs.** Each conversation is one Sentry trace and one Sentry conversation. English and Indonesian versions of a task run back to back, and the language that goes first alternates. Temperature is 0. Only complete pairs are compared.

**Metrics.** Tokens come from the provider's `usage` object. Latency is the sum of model call times and leaves out waiting for the free quota, which has its own span. A failed tool call is one that returned an error. A misread is a tool call that succeeded on a wrong value, such as `350.000` read as 350. A run is wrong when any requested field in its RESULT line differs from the key.

**Verification.** `agent/tracing.py` reads the HTTP body below both the OpenAI SDK and Sentry. `harness/verify.py` reads the stored spans back from Sentry and compares them call by call.

## Limitations

- The service data is fictional.
- 30 tasks and a small set of models. Groq's free plan allows 100 requests per model per day, so each cell runs once instead of the three repeats first planned. The intervals in `summary.json` come from resampling task pairs, not from repeats.
- The v1 tools are English-first on purpose: they read `350,000`, `350k` and `next Monday`, not `350.000`, `350rb` or `Senin depan`. This mirrors common tool code, and it was written by the author of the benchmark. The failure counts describe this kind of tool, not every agent.
- Tool, service and document ids are in English for both languages.
- Two of the models share one tokenizer, so their token overhead is expected to be similar.
- Cost figures are estimates from public prices. The runs themselves were free.
