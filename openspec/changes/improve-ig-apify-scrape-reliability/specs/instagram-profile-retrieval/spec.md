## ADDED Requirements

### Requirement: Outcome is resolved per username
The system SHALL assign each requested username its own outcome from the items returned by Apify, regardless of how many usernames share the run. A returned profile with its data MUST be treated as successful even when the run did not end as `SUCCEEDED`.

#### Scenario: Complete batch
- **WHEN** a run with 10 usernames ends as `SUCCEEDED` and returns 10 profiles
- **THEN** the 10 usernames are reported as successful and no second run is launched

#### Scenario: Run ends before completing the batch
- **WHEN** a run with 10 usernames ends as `TIMED-OUT` after returning 8 profiles
- **THEN** the 8 returned profiles are kept
- **AND** only the 2 usernames without a result remain unresolved

#### Scenario: Successful run with a missing username
- **WHEN** a run ends as `SUCCEEDED` but one requested username has no item
- **THEN** that username remains unresolved and is not reported as nonexistent

### Requirement: Nonexistent profiles require explicit confirmation
The system SHALL report a username as nonexistent only when Apify returns an item for it with the error `not_found`. A missing item, an item with another error or an item without profile data MUST NOT be reported as nonexistent.

#### Scenario: Apify confirms the profile does not exist
- **WHEN** the item for a username contains the error `not_found`
- **THEN** the username is reported as nonexistent and is not requested again

#### Scenario: Apify returns another error
- **WHEN** the item for a username contains an error other than `not_found`
- **THEN** the username remains unresolved

### Requirement: Unresolved usernames get one second run
The system SHALL launch at most one additional run per batch, containing only the unresolved usernames. Usernames still unresolved after it MUST be reported as failed.

#### Scenario: Second run recovers the missing profiles
- **WHEN** 2 of 10 usernames are unresolved and the second run returns both
- **THEN** the second run requests only those 2 usernames
- **AND** the batch reports 10 successful profiles

#### Scenario: Username is still missing
- **WHEN** a username has no definitive result after the second run
- **THEN** it is reported as failed, not as nonexistent
- **AND** the profiles already obtained are still saved

#### Scenario: Second run raises an error
- **WHEN** the second run cannot be started or read
- **THEN** the results of the first run are kept and only the unresolved usernames are reported as failed

#### Scenario: Failed usernames are not charged
- **WHEN** a job finishes with 8 successful and 2 failed usernames
- **THEN** the user is charged for 8 profiles

### Requirement: Permanent errors are not retried
The system SHALL NOT launch a second run when Apify rejects the request for a permanent reason, such as invalid credentials, insufficient balance or invalid input.

#### Scenario: Invalid token
- **WHEN** Apify rejects the first run with an authentication error
- **THEN** every username in the batch is reported as failed and no second run is launched

### Requirement: Runs have a bounded duration
The system SHALL limit each Apify run to 120 seconds and MUST NOT wait indefinitely for a run to reach a final status. When the wait ends without a final status, the system SHALL request that the run be aborted and use the items already available.

#### Scenario: Run exceeds its limit
- **WHEN** a run reaches 120 seconds without finishing
- **THEN** the run is stopped and its available profiles are kept
- **AND** the remaining usernames follow the second-run rule

#### Scenario: Run never reports a final status
- **WHEN** the waiting period ends and the run is still reported as running
- **THEN** the system requests its abortion and continues processing the job
