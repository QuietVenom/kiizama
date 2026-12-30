## ADDED Requirements

### Requirement: The user chooses the platform
The system SHALL let the user search creators on Instagram or TikTok, and MUST identify the platform of each result, job and history entry.

#### Scenario: TikTok search
- **WHEN** a user searches for a username on TikTok
- **THEN** only TikTok profiles are searched and the results are identified as TikTok

#### Scenario: TikTok URL
- **WHEN** a user enters `https://www.tiktok.com/@chase_ai_`
- **THEN** the system recognizes the username `chase_ai_` on TikTok

### Requirement: The detail shows TikTok metrics
The TikTok profile detail SHALL show followers, following, total likes and the metrics of the analyzed videos.

#### Scenario: Open a TikTok profile
- **WHEN** a user opens the detail of a TikTok profile
- **THEN** they see those metrics without posts or reels sections from Instagram
