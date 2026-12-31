## ADDED Requirements

### Requirement: Hidden likes are stored as not available
The system SHALL interpret a negative like count from Apify as hidden by the account and store it as not available. It MUST NOT store it as a negative number or as zero.

#### Scenario: Post with hidden likes
- **WHEN** Apify returns a post with a like count of `-1`
- **THEN** the post is saved with its likes not available and its comments unchanged

#### Scenario: Post with zero likes
- **WHEN** Apify returns a post with a like count of `0`
- **THEN** the post is saved with zero likes and counts toward the metrics

### Requirement: Metrics use only posts with visible likes
The system SHALL calculate total likes, average likes and engagement rates using only posts with visible likes. Comment totals and averages MUST include all posts.

#### Scenario: Some posts hide their likes
- **WHEN** a profile has 10 posts with visible likes and 2 with hidden likes
- **THEN** average likes and engagement rates are calculated over 10 posts
- **AND** average comments is calculated over 12 posts

#### Scenario: All posts hide their likes
- **WHEN** all the posts of a profile hide their likes
- **THEN** no like total, like average or engagement rate is negative

### Requirement: Hidden likes are shown as not available
The profile detail and the Instagram report SHALL show the likes and engagement of a post with hidden likes as not available. When no analyzed post has visible likes, the profile's like totals, like averages and post engagement rates MUST also be shown as not available. Negative values saved before this change MUST be handled in the same way.

#### Scenario: Profile detail with hidden likes
- **WHEN** a user opens a profile whose 12 posts hide their likes
- **THEN** likes and post engagement appear as not available and comments show their real value

#### Scenario: Report with some hidden likes
- **WHEN** an Instagram report includes posts with visible and hidden likes
- **THEN** its totals and engagement rate use only the posts with visible likes
- **AND** each post with hidden likes is marked as not available

#### Scenario: Profile saved before the change
- **WHEN** a stored profile still contains negative like counts
- **THEN** the detail and the report show them as not available without waiting for a refresh

### Requirement: Reputation strategies treat fully hidden likes as missing data
When every analyzed post of a creator hides its likes, the campaign and creator reputation strategies SHALL send like totals and post engagement rates to the AI as not available, and MUST NOT send them as zero. The AI instructions MUST state that this is missing data and not evidence of low performance. The generated reports SHALL show those metrics as not available.

#### Scenario: Creator hides all likes
- **WHEN** a reputation strategy is generated for a creator whose posts all hide their likes
- **THEN** the AI receives like totals and post engagement rates as not available, with the instruction not to infer weak performance
- **AND** the report shows those metrics as `NA`

#### Scenario: Some likes are visible
- **WHEN** at least one analyzed post shows its likes, even if it has zero
- **THEN** the strategy uses the stored like and engagement metrics
