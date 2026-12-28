## 1. Apify retrieval

- [x] 1.1 Classify each requested username as successful, nonexistent (`not_found` only) or unresolved, and update the test that treats a missing `id` as nonexistent.
- [x] 1.2 Limit each run to 120 s and the client's wait to about 150 s; request an abort when there is no final status and read the available items.
- [x] 1.3 Launch one second run with only the unresolved usernames, merge both results, and skip it on permanent errors.
- [x] 1.4 Set the batch error only when no username has a definitive outcome, so partial results are analyzed and saved.
- [x] 1.5 Log run status, unresolved usernames count, second runs and unexpected item errors.
- [x] 1.6 Add tests, faking only the Apify client: full batch, `TIMED-OUT` with 8/10, missing item in a `SUCCEEDED` run, recovery, still missing, second-run error, 401 and a run that never finishes.

## 2. AI analysis

- [x] 2.1 Define `gpt-6-luna` and reasoning effort `none` once in `scrape_core`, and use them in the job service and in `IG_OPENAI_REQUEST`, adding the optional reasoning field to `OpenAIRequestTemplate`.
- [x] 2.2 Limit the job's OpenAI client to 60 s per attempt and one retry.
- [x] 2.3 Keep stored categories and roles when the new analysis is empty, and match each analysis to its profile by username.
- [x] 2.4 Add tests for the request configuration and for persistence with a failed analysis, a partial analysis, a new profile and a successful analysis.

## 3. Hidden likes

- [x] 3.1 Convert negative like counts to not available in the Apify adapter.
- [x] 3.2 Calculate likes and engagement only with posts whose likes are visible, keeping comments over all posts.
- [x] 3.3 Show hidden likes and the metrics that depend on them as not available in the creator detail dialog, including negative values already stored.
- [x] 3.4 Apply the same rule to the Instagram report generator and template.
- [x] 3.5 Add tests for all, some and no hidden likes, zero likes, the report, and the detail dialog.
- [x] 3.6 Send fully hidden likes to the reputation strategies as not available, explain it in both prompts, show `NA` in both reports, and add tests.

## 4. Verification

- [x] 4.1 Add an integration test of a job with 8 successful and 2 failed usernames: 8 profiles saved, 8 charged and the 2 reported as failed.
- [x] 4.2 Run backend lint, the related backend and frontend tests, and confirm that the generated API client does not change.
- [x] 4.3 Run one controlled local check with real Apify and OpenAI calls: existing and nonexistent usernames, plus an account with hidden likes.
