## ADDED Requirements

### Requirement: TikTok profiles are classified with their own instructions
The system SHALL classify TikTok profiles into categories and roles with instructions and data specific to TikTok, using the same catalogs as Instagram.

#### Scenario: Profile classified
- **WHEN** a TikTok profile is retrieved
- **THEN** the analysis receives its bio, followers and video captions and metrics
- **AND** its categories and roles belong to the existing catalogs

### Requirement: A failed analysis does not lose the retrieval
The system SHALL save the profile even when its analysis fails, and MUST keep its previous categories and roles.

#### Scenario: Analysis not available
- **WHEN** the analysis of an already classified profile fails
- **THEN** the new metrics are saved and its categories and roles do not change
