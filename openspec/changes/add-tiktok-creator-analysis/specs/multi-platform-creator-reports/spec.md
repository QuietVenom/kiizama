## ADDED Requirements

### Requirement: The user combines profiles in a report
The system SHALL let the user choose Instagram profiles, TikTok profiles or both for the same report.

#### Scenario: Both platforms
- **WHEN** a user chooses one Instagram profile and one TikTok profile
- **THEN** a single report includes both, each identified by its platform

#### Scenario: Instagram only
- **WHEN** a user chooses only Instagram profiles
- **THEN** the report is generated as it is today

### Requirement: Profiles are not linked automatically
The system MUST NOT state or assume that two profiles belong to the same person because of their name or username.

#### Scenario: Same username on both platforms
- **WHEN** a profile exists with the same username on Instagram and TikTok
- **THEN** the system does not add the other profile to the report unless the user chooses it

### Requirement: Metrics keep their platform
The report SHALL present metrics by platform and MUST NOT add followers or average engagement rates across platforms.

#### Scenario: Combined report
- **WHEN** a report includes both platforms
- **THEN** followers and engagement appear separately for each profile
