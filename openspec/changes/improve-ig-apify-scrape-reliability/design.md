## Context

Instagram jobs run in the backend: they call `apify/instagram-profile-scraper` with up to 10 usernames, classify the results with OpenAI and save them to Postgres. The Apify adapter ignores the run status and marks every username without an item as nonexistent. The job runner's 3 attempts do not help because the adapter catches its own errors.

Validated on 2026-12-23 with real calls:

| Case | Result |
| --- | --- |
| 4 batches of 10 | `SUCCEEDED`, 10/10 items, 7–17 s |
| 5 existing + 2 nonexistent | `SUCCEEDED`, 7/7 items, 44 s (slowest run seen) |
| Batch of 10 limited to 6 s | `TIMED-OUT`, 8/10 items; current code reports the other 2 as nonexistent |
| Nonexistent username | Item with `error: "not_found"`, no `id`; same answer when repeated |
| Invalid token / empty input | `ApifyApiError` 401 / 400 |
| Wait ends early | Client returns the run as `RUNNING`, without raising |
| Account hiding likes | `likesCount: -1` on its 12 posts; stored total of -12 |
| `gpt-6-luna`, effort `none`, 10 profiles | Median 2.6 s, max 4.1 s over 6 calls |
| `gpt-6-luna`, default effort, 10 profiles | Median 8 s, about 4 times the output tokens |

`FAILED` and `ABORTED` were not reproduced; they are documented Apify final statuses.

## Goals / Non-Goals

**Goals:** never report a real profile as nonexistent because of an incomplete run; recover missing profiles without repeating the whole batch; bound external waits; leave the model that is being shut down; stop showing negative likes.

**Non-Goals:** changing queues, job attempts, billing or job statuses; post dates, views, reels or pinned posts; reclassifying stored profiles; migrating `gpt-5.4` or `gpt-5.4-mini`; making like metrics nullable in the database.

## Decisions

### 1. Resolve by username inside the Apify adapter

After each run, classify the requested usernames as successful, nonexistent or unresolved. Send the unresolved ones to a second run and merge both results. The status is used for logging and to explain failures; the items decide the outcome, so a `TIMED-OUT` run still contributes the profiles it returned.

Alternative: raise and use the job runner's attempts. Rejected because the job would wait at least for its 90 s lease to expire and repeat, and pay for, the whole batch.

### 2. Keep the batch-level error empty on partial success

Both AI enrichment and persistence return immediately when `response.error` is set. If a partial batch set it, the profiles already obtained would be discarded. Unresolved usernames therefore carry their own error, and `response.error` is set only when no username obtained a definitive outcome.

### 3. Trust `not_found` without confirming it

Two such usernames gave the same answer in every repetition, and Apify charges for each of these items. Any other item without profile data is unresolved. This changes the current rule, where an item without an `id` means nonexistent, and its unit test.

### 4. Limit of 120 s per run, with a wait slightly longer

Pass a 120 s run timeout, almost 3 times the slowest run observed. Also limit the client's wait to about 150 s as protection if Apify does not report a final status; in that case request an abort, tolerate its failure, and read the available items. The worst case is about 5 minutes per job. The runner renews its lease separately while it waits.

Keep these values as named constants. Environment variables can be added if operating them shows the need.

### 5. Separate permanent from temporary errors

`ApifyApiError` with a 4xx status, except 408 and 429, is permanent and ends the batch. Other errors leave the usernames unresolved and allow the second run. The Apify client already retries network failures, 429 and 5xx responses on each HTTP call.

### 6. One model definition

Define the model and reasoning configuration once in `scrape_core`, and use it from the job analysis service and from the backend's `IG_OPENAI_REQUEST`. Today the model name is repeated in both places. `gpt-6-luna` has no dated snapshot, so the alias is used.

`OpenAIRequestTemplate` does not carry a reasoning setting yet, so it needs that optional field for the backend route to send it.

Effort `none` must be sent explicitly because the model's default is `medium`. It matches how `gpt-5.4-nano` works today.

### 7. OpenAI limit of 60 s with one retry

The slowest call with 10 profiles took 4.1 s. A 60 s limit leaves room for long captions and replaces the client defaults of 10 minutes and 2 retries.

### 8. Preserve labels in persistence

Update categories and roles only when the new lists are not empty. The response schema requires at least one of each, so an empty list always means there was no analysis. This rule applies to both Apify and the worker.

Match each analysis to its profile by username. The previous code matched by position, so an omitted profile shifted the labels of the following ones to the wrong accounts.

### 9. Normalize hidden likes on input, without a migration

Convert negative counts to `None` in the Apify adapter; the post's `like_count` already allows it. Metrics use only posts with visible likes. Including a hidden post's comments in the engagement rate would present it as lower than it is, so the entire post is excluded from that rate.

The aggregate columns are not nullable and stay at `0` when there are no visible likes. The profile detail and Instagram report derive "not available" from the posts, treating both `None` and negative values as hidden. That also covers rows saved before this change.

Reputation strategies also derive this from the posts: when none has visible likes, the three like-dependent metrics are `null` in the AI input and `NA` in the report, and the prompts explain the meaning. Aggregates of older rows with only some negative likes are not recalculated there; they are corrected when the profile is refreshed.

Alternative: nullable aggregates. Rejected because it requires a migration and an API contract change for a presentation detail that the posts already resolve.

## Risks / Trade-offs

- [Second run adds time and cost] → It happens only when usernames are missing and includes only those.
- [Apify changes the `not_found` value] → The username is reported as failed instead of nonexistent, which is the safer error. Log unexpected item errors.
- [An account returns under a different username than requested] → It is retried and reported as failed; not observed in tests. Log it for diagnosis.
- [Labels change with the new model] → Expected; profiles receive new labels as they are refreshed, and directory filters may return different profiles.
- [Old labels remain after repeated AI failures] → Accepted; they are more useful than empty labels, and failures are logged.
- [Brand intelligence reports use stored aggregates] → An account with all likes hidden appears there with 0 likes and 0% engagement instead of negative values. Showing "not available" there is outside this change.
- [The synchronous superuser endpoint shares the adapter] → It can take several minutes in the worst case; the asynchronous flow is not affected.

## Migration Plan

1. Deploy the backend and frontend normally. No migration or new variables.
2. Check a batch with existing and nonexistent usernames, and an account with hidden likes.
3. Review logs for second runs, unexpected item errors and AI failures.

Roll back by redeploying the previous version. The saved data remains compatible. The previous model is available only until April 1, 2027.

## References

- https://developers.openai.com/api/docs/deprecations
- https://developers.openai.com/api/docs/models/gpt-6-luna
- https://apify.com/apify/instagram-profile-scraper
