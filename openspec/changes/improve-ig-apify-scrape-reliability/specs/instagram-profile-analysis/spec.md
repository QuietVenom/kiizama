## ADDED Requirements

### Requirement: Classification uses a supported model without extended reasoning
The system SHALL classify Instagram profiles with `gpt-6-luna` and MUST explicitly request reasoning effort `none`. Every entry point that classifies Instagram profiles MUST use the same model and reasoning configuration.

#### Scenario: Batch classification
- **WHEN** a job classifies the profiles it obtained
- **THEN** the request uses `gpt-6-luna` with reasoning effort `none`
- **AND** the labels belong to the existing category and role catalogs

### Requirement: AI analysis never blocks the profile result
The system SHALL limit each classification attempt made by a scrape job to 60 seconds and MUST make at most one retry. If classification fails, the obtained profiles MUST still be saved and reported as successful.

#### Scenario: OpenAI does not respond
- **WHEN** both classification attempts fail or time out
- **THEN** the profiles, posts and metrics are saved
- **AND** the job reports those profiles as successful

### Requirement: Previous labels survive a failed analysis
The system SHALL replace a profile's stored categories and roles only when the new analysis provides them.

#### Scenario: Existing profile and failed analysis
- **WHEN** a profile with stored categories and roles is refreshed and its analysis fails
- **THEN** its data is updated and its previous categories and roles are kept

#### Scenario: Analysis omits one profile of the batch
- **WHEN** the analysis returns labels for 9 of 10 profiles
- **THEN** 9 profiles receive the new labels and the omitted one keeps its previous labels

#### Scenario: New profile and failed analysis
- **WHEN** a profile is saved for the first time and its analysis fails
- **THEN** it is saved without categories or roles

#### Scenario: Successful analysis
- **WHEN** a refreshed profile receives new categories and roles
- **THEN** the new labels replace the previous ones
