## Why

Kiizama only analyzes Instagram creators, but many creators work mainly on TikTok. The existing flow (queue, credits, AI classification, reports) can be extended to TikTok if the parts tied to Instagram are separated from the parts that are common.

This is a parent change. Phase 1 evaluates the Apify actors with real profiles, and its findings adjust the following phases before each one starts.

## What Changes

- **Phase 1, evaluation:** compare TikTok actors with real creators outside the application, and choose which one to use. This manual flow is temporary: nothing is saved or charged to users.
- **Phase 2, shared base:** separate what is common to both platforms (running an actor, retrying by username, calling OpenAI) from what each platform defines (actor id, input, response mapping, prompt). Instagram keeps its current behavior.
- **Phase 3, data:** new TikTok tables for profiles, videos, metrics, snapshots and jobs. The owner applies the migration to Supabase from their computer before the release.
- **Phase 4, jobs, credits and AI:** queued TikTok retrieval. Instagram and TikTok use the same credit balance.
- **Phase 5, search and detail:** the user chooses the platform and sees TikTok profiles with their own metrics.
- **Phase 6, reports:** the user chooses which Instagram and TikTok profiles go into the same report.

Out of scope: deciding automatically that two profiles belong to the same person, total plays of a whole TikTok account (no evaluated actor returns it), comments, transcripts, video downloads, recommended TikTok profiles, and the Playwright worker.

## Capabilities

### New Capabilities

- `tiktok-profile-retrieval`: How a batch of TikTok usernames is resolved through Apify, which data is required and how unreliable results are handled.
- `tiktok-profile-data`: What is stored for each TikTok profile, how its metrics are calculated and when it expires.
- `tiktok-profile-jobs`: Queued retrieval and the credit balance shared by both platforms.
- `tiktok-profile-analysis`: AI classification of TikTok profiles into categories and roles.
- `creator-platform-selection`: Searching and viewing creators by platform.
- `multi-platform-creator-reports`: Reports that combine the Instagram and TikTok profiles chosen by the user.

### Modified Capabilities

None. The Instagram requirements stay the same.

## Impact

- `packages/scrape_core`: shared Apify and analysis base, and a new TikTok module.
- `backend`: TikTok feature module and routes, billing entry point, OpenAI prompt, reports, and one Alembic migration that only adds tables.
- `frontend`: creators search, profile detail, search history, report forms, live events, translations in 3 languages, and the generated API client.
- Supabase: the owner applies the migration manually.
- Apify: a new actor, and a run limit shared with Instagram.
