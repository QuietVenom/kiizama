## ADDED Requirements

### Requirement: TikTok retrieval returns profile and video metrics
For each TikTok profile found, the system SHALL obtain its followers, following and total likes, together with the views, likes, comments, shares and saves of up to 12 recent videos. Pinned videos MUST NOT be included.

#### Scenario: Public profile with videos
- **WHEN** a public profile with more than 12 videos is retrieved
- **THEN** its followers, following and total likes are returned
- **AND** its 12 most recent non-pinned videos are returned with their metrics

#### Scenario: Profile with fewer videos
- **WHEN** a profile has 11 videos available
- **THEN** the 11 videos are returned and the profile is successful

#### Scenario: Actor returns a pinned video
- **WHEN** the actor returns a video marked as pinned
- **THEN** that video is discarded

### Requirement: Private and empty profiles are valid results
The system SHALL treat a private profile, or one without videos, as found when its profile data is available.

#### Scenario: Private profile
- **WHEN** a private profile is returned with its profile data and no videos
- **THEN** the profile is successful and identified as private

### Requirement: Each username has its own outcome
The system SHALL resolve each requested username from the data returned for it, regardless of the run status. Usernames without a definitive result MUST be requested once more, without repeating the ones already resolved.

#### Scenario: Successful run without items
- **WHEN** a run ends as `SUCCEEDED` without returning items
- **THEN** all its usernames remain unresolved and are requested once more

#### Scenario: Partial batch
- **WHEN** a run returns 9 of 10 profiles
- **THEN** the 9 profiles are kept and only the missing one is requested again

### Requirement: False zeros are not accepted
The system SHALL treat as unresolved a profile reported with 0 followers and 0 following when it has likes or videos. These zeros MUST NOT be saved or shown as real metrics.

#### Scenario: Real creator reported with zeros
- **WHEN** a profile with 1,113 videos is returned with 0 followers and 0 following
- **THEN** the profile is requested again

#### Scenario: Zeros persist
- **WHEN** the second attempt returns the same zeros
- **THEN** the username is reported as failed

### Requirement: Nonexistent profiles require explicit confirmation
The system SHALL report a TikTok username as nonexistent only when an actor states it explicitly. A missing item MUST NOT be enough.

#### Scenario: Confirmed nonexistent
- **WHEN** an actor returns `NOT_FOUND` for a username
- **THEN** the username is reported as nonexistent

#### Scenario: No answer for a username
- **WHEN** both attempts end without data or confirmation for a username
- **THEN** the username is reported as failed, not as nonexistent
