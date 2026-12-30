## ADDED Requirements

### Requirement: TikTok retrieval runs in the background
The system SHALL process TikTok requests as background jobs and notify the user when they end, as it does with Instagram.

#### Scenario: Job completed
- **WHEN** a TikTok job ends
- **THEN** its owner receives an event with the outcome of each username

### Requirement: Requests are split into batches of up to 10 profiles
The system SHALL accept up to 50 TikTok usernames per search and process them in jobs of up to 10, as it does with Instagram. A job request with more than 10 usernames MUST be rejected, never cut silently.

#### Scenario: Search with 50 profiles
- **WHEN** a user requests 50 TikTok profiles that need a retrieval
- **THEN** 5 independent jobs of 10 profiles are created

#### Scenario: One batch fails
- **WHEN** one of the 5 jobs fails
- **THEN** the other 4 keep their results and charges

### Requirement: Both platforms share one credit balance
The system SHALL charge Instagram and TikTok profiles to the same balance, 1 credit for each successful profile. Failed, nonexistent and still current profiles MUST NOT be charged.

#### Scenario: Balance used on both platforms
- **WHEN** a user with 50 credits obtains 30 Instagram profiles and 20 TikTok profiles
- **THEN** the balance is 0 and new requests on either platform are rejected for lack of credits

#### Scenario: Partially successful job
- **WHEN** a TikTok job with 10 usernames obtains 8 profiles
- **THEN** 8 credits are charged and 2 are released

### Requirement: Instagram keeps working the same
Adding TikTok MUST NOT change the results, charges or limits of Instagram requests.

#### Scenario: Instagram request
- **WHEN** a user requests Instagram profiles
- **THEN** the outcome and the charge are the same as before TikTok was added
