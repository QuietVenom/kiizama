## ADDED Requirements

### Requirement: TikTok data is stored separately
The system SHALL store TikTok profiles, videos, metrics, snapshots and jobs separately from Instagram data.

#### Scenario: Same username on both platforms
- **WHEN** the same username is saved from Instagram and from TikTok
- **THEN** both profiles exist independently and neither modifies the other

### Requirement: Large totals are stored completely
The system SHALL store follower, like and view totals above 2,147,483,647 without error or loss.

#### Scenario: Billions of likes
- **WHEN** a profile with 3,000,000,000 total likes is saved
- **THEN** the exact value is stored and returned

### Requirement: Engagement is based on views
The system SHALL calculate the TikTok engagement rate from the views of the retrieved videos, not from followers. When there are no views, the rate MUST be shown as not available.

#### Scenario: Videos with views
- **WHEN** the retrieved videos have views and interactions
- **THEN** the engagement rate is the interactions divided by those views

#### Scenario: Profile without videos
- **WHEN** a profile has no videos
- **THEN** its engagement rate is not available, instead of 0%

### Requirement: Save rate is a separate value
The system SHALL calculate the save rate as saves divided by views of the retrieved videos, and present it apart from the engagement rate. When there are no views, it MUST be shown as not available.

#### Scenario: Videos with saves
- **WHEN** the retrieved videos add up to 1,000 views, 60 likes, 5 comments, 5 shares and 30 saves
- **THEN** the engagement rate is 7% and the save rate is 3%

### Requirement: Plays are identified by their scope
The system SHALL present total and average plays as belonging to the analyzed videos, never as the total of the account.

#### Scenario: Profile detail
- **WHEN** a user sees the plays of a profile with 12 analyzed videos
- **THEN** the text states that they correspond to those 12 videos

### Requirement: Profiles expire by retrieval date
The system SHALL request a TikTok profile again only when 24 hours have passed since its last successful retrieval.

#### Scenario: Current profile requested again
- **WHEN** a requested profile has not expired
- **THEN** the stored profile is used without calling Apify or charging a credit
