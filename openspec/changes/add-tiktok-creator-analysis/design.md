## Context

Instagram profiles are retrieved by a backend runner that takes jobs from Redis, calls an Apify actor, classifies with OpenAI and saves to Postgres.

| Already common | Common once separated | Specific to each platform |
| --- | --- | --- |
| Redis queue, leases and heartbeats | Running, waiting, retrying and aborting an actor | Actor id, input and response mapping |
| User events, rate limits | OpenAI client, model, time limits and response parsing | Prompt and data sent to the model |
| Credit reservation and settlement | Job executor and runner | Tables, metrics, profile detail |

The Instagram adapter already receives `actor_id` as a parameter, and prompts are already constants used through `OpenAIRequestTemplate`. Two rules depend on Instagram: a profile expires with its Instagram picture URL, and report pictures are accepted only from Instagram hosts.

### Actor evaluation (2026-12-27, Apify Free plan, about $0.91 USD)

Profiles: `chase_ai_`, `dylan.page`, `dubbyofolde`, `ishiwarakimi`, one invented username, three generic accounts (one private, two without videos) and six brands to complete batches of 10.

| | `clockworks/tiktok-profile-scraper` | `clockworks/tiktok-scraper` | `apidojo/tiktok-scraper` | `socialscrapers/tiktok-profile-scraper` |
| --- | --- | --- | --- | --- |
| Cost per profile with 12 videos | $0.036 | $0.044 | $0.0036 | $0.0035 |
| Followers, following, total likes | Yes; large numbers rounded (184,600) | Yes; rounded | Yes; exact | Yes; exact (184,632) |
| Views, likes, comments, shares, saves per video | Yes | Yes, same videos | Yes | Yes, same values |
| Total plays of the account | No | No | No | No |
| Verified badge | Correct | Correct | `true` for all 4, including an account with 804 followers | Correct |
| Nonexistent username | `NOT_FOUND` item, charged | `NOT_FOUND` item, charged | Item with code `C027` | No item; named only in the status message |
| Private or empty account | Profile data and a note | Profile data and a note | `noResults`, no username or data | Profile data |
| Pinned videos excluded when requested | No: 2 returned | No: 2 returned | None seen in 2 videos per profile | Yes |
| Time | 23–26 s for 5; 24 s for 10 | 24 s for 5; 28 s for 10 | 17 s for 5 | 11–12 s for 5; 10–16 s for 10, three at once |
| False zero in followers and following | Not seen | 1 profile in 1 of 2 runs | Not seen | 1 profile in 1 of 3 batches of 10 |
| Run cut short | `TIMED-OUT`, complete profiles kept | Not tested | Not tested | `SUCCEEDED` with 0 items |
| Free plan limit | None found | None found; run cap must be at least $0.50 | 5 runs a month, 10 items each | None found |
| Total users in the Store | 78,700 | 442,500 | 18,200 | 310 |

Instagram costs $0.0026 USD per profile. The batches of 10 used 4 videos per profile. `apidojo` could only be tested with 2 videos per profile.

## Goals / Non-Goals

**Goals:** analyze TikTok creators with the same flow users already know; share code where both platforms do the same; keep Instagram unchanged; never show wrong zeros as real metrics.

**Non-Goals:** a generic framework for any social network; merging both platforms in the same tables; matching profiles of the same person.

## Decisions

### 1. Main and backup actors (confirmed by the owner on 2026-12-27)

Use `socialscrapers/tiktok-profile-scraper` first and `clockworks/tiktok-profile-scraper` only for the usernames it leaves unresolved. The first is the cheapest and fastest, returns exact numbers, and has no plan limit. Its weak points are few users and unclear answers for missing accounts. The second covers both: it is widely used and says `NOT_FOUND` explicitly. This keeps the existing rule of one second run with only the unresolved usernames.

Alternatives:
- Only `clockworks/tiktok-profile-scraper`: simplest and most proven, but about 10 times the cost, which matters because credits are shared.
- `clockworks/tiktok-scraper`: same videos and developer, more expensive. Its extras are hashtag and keyword search, which are not needed.
- `apidojo/tiktok-scraper`: cheap and exact, but requires a paid Apify plan, reports a wrong verified badge, and returns nothing useful for private or empty accounts.

### 2. Items decide the outcome, not the run status

`SUCCEEDED` can come with 0 items, so each username is resolved from its own data. A profile with 0 followers and 0 following that has likes or videos is treated as unresolved and requested again.

A username the main actor does not return goes to the backup, which confirms whether it exists. The owner chose to start this way and see how it works. In the test batch of 5, that second run took about 30 of the 58 seconds.

Possible later improvement: `socialscrapers` also writes a `SUMMARY` record in the run's key-value store with one outcome per username, including `not_found`. Reading it would avoid the second run for nonexistent users. It was missing in the run cut short, so the backup would still be needed.

### 3. Extract a shared base only for what already exists twice

The base runs the actor with time limits, aborts, separates resolved from unresolved usernames and launches the second run. Each platform provides actor id, input builder and item mapper. The same applies to OpenAI: shared call, own prompt and input. The extraction is done first and on its own, with the existing Instagram tests as the safety net.

Alternative: copy the Instagram module. Rejected because every later fix would have to be made twice.

### 4. Separate TikTok tables

Instagram tables have a unique username and a unique `ig_id`, so the same username on both platforms would collide, and their metrics have no shares or saves. New tables in schema `private`:

| Table | Content |
| --- | --- |
| `tiktok_profiles` | TikTok id, username, name, bio, link, picture, verified, private, followers, following, total likes, video count, AI categories and roles |
| `tiktok_videos_documents` | The videos of one retrieval, as JSON |
| `tiktok_metrics` | Totals and averages of views, likes, comments, shares and saves, engagement rate and save rate |
| `tiktok_profile_snapshots` | Joins profile, videos and metrics with the retrieval date |
| `tiktok_scrape_jobs` | Same columns as the Instagram jobs table |

The migration also schedules the hourly deletion of expired TikTok jobs with `pg_cron`, as Instagram does, so phase 5 needs no second migration. Without `pg_cron`, that step is skipped.

Follower and like totals use 64-bit integers: `dylan.page` already has 1.94 billion likes, close to the 32-bit limit of 2.15 billion.

### 5. Metrics based on views

The engagement rate is `(likes + comments + shares) / views` over the retrieved videos (confirmed by the owner). A second value, the save rate, is `saves / views` over the same videos, and is always shown apart: in the evaluated profiles, adding saves almost doubled the rate of two creators. Both are stored in `tiktok_metrics` and are empty when there are no views.

The engagement formula is the definition TikTok publishes for its own creator campaign reports (TikTok One). Other tools add saves or divide by followers, so the formula is shown next to the value. Instagram divides by followers, so the rates of both platforms are never averaged or compared directly.

The total and average plays shown belong to the analyzed videos and are labeled that way. Adding up a whole account would mean paying for every video (2,900 for `dylan.page`).

### 6. Expiration by retrieval date

A TikTok profile expires 24 hours after its last successful retrieval (confirmed by the owner), instead of depending on the picture URL as Instagram does. Picture URLs lasted about 47 hours.

It is calculated from `updated_at` in `tiktok_profiles`, the same audit field Instagram already has, so no column is added. For the date to be reliable, only saving a successful retrieval may change `updated_at` in that table.

### 7. One credit balance

TikTok reserves and settles against the existing credit (`ig_scraper_apify`, shown as "Profiles"), with its own endpoint key for traceability. One successful profile uses 1 credit on either platform. Plans and limits do not change.

### 8. The owner applies the migration to Supabase before the release

The migration only adds tables, so the version in production keeps working after it. The owner runs Alembic from their computer against Supabase before the merge, because every merge to `main` publishes automatically. This allows reviewing the SQL and confirming the result before any new code depends on it. The Fly release step also runs `alembic upgrade head`; it will find nothing pending.

The connection is the shared pooler in session mode: `*.pooler.supabase.com`, port 5432. It works over IPv4 and behaves like a normal Postgres session, which is what Alembic needs. The same host on port 6543 is transaction mode: it does not support prepared statements and loses session state, so it is not used for migrations. The direct connection is also valid, but needs IPv6 or a paid add-on.

The migration goes first to Supabase DEV, where both platforms are tested, and then once to PROD. The root `.env` has both URLs on that session pooler, with DEV active and PROD commented out; the owner switches them only for the PROD migration and returns to DEV afterwards. Any Alembic command run directly on the computer reaches the active Supabase project, so downgrades are tested only inside the Compose or test database.

### 9. No new Fly secrets expected

TikTok uses `APIFY_API_TOKEN`, `OPENAI_API_KEY` and `DATABASE_URL_PRODUCTION_INTERNAL`, already present in `kiizama-backend`. Actor ids are constants, and settings that are not secret, such as the TikTok concurrency, go in `fly.backend.toml`. If a phase adds a secret, it is added to Fly before its merge. A new Apify account would also require updating `APIFY_API_TOKEN`.

## Risks / Trade-offs

- [The main actor has few users and could disappear or break] → The backup actor resolves what is missing, even when Apify rejects the main one permanently; actor ids are defined in one place.
- [Wrong zeros reach the user] → Decision 2, with tests that use the observed case.
- [Apify Free allows 5 concurrent runs and $5 a month, shared with Instagram] → Limit TikTok concurrency and decide on a paid plan before opening the feature to users.
- [Mostly backup runs would raise the cost] → Log how many usernames go to the backup actor.
- [The shared base changes Instagram] → Separate step, no behavior changes, full Instagram suite before continuing.
- [A migration run against the wrong database] → The manual steps confirm the project and the current revision, and review the SQL first.
- [A development downgrade reaches Supabase through `.env`] → Test migrations only inside Compose or the test harness.

## Migration Plan

Each phase is released separately and leaves the application working. Users see TikTok only from phase 5 onwards.

1. The owner applies the migration to Supabase DEV, both platforms are tested there, and then the owner applies it to PROD.
2. The owner adds to Fly any secret introduced by the phase.
3. Merge to `main`; Fly deploys the backend and then the frontend.
4. Rollback: return to the previous version. The new tables can stay, because nothing else uses them.

## Open Questions

- Phase 5: do new searches start with Instagram selected, or without a platform?
- Phase 6: which reports combine platforms first, and how the PDF is arranged.
