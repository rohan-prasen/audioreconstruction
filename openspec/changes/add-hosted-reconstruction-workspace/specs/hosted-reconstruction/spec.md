## ADDED Requirements

### Requirement: Identity and selection

The hosted workspace SHALL offer Clerk sign-in and explicit guest access and display the caller's usable allowance and eligibility limits.

#### Scenario: First-time visitor

- **WHEN** a visitor opens the app without a stored guest session or Clerk sign-in
- **THEN** they can choose either identity before reaching the uploader

### Requirement: Batch and per-track outcomes

The workspace SHALL upload MP3s directly to the provided storage slots and submit the resulting IDs using an idempotency key.

#### Scenario: Partial batch

- **WHEN** some tracks complete and others fail or are rejected
- **THEN** each row shows its own outcome and each completed track can be downloaded immediately

### Requirement: Return to work

The workspace SHALL recover active and recent batches by identity in the same browser.

#### Scenario: Recover or collect

- **WHEN** a listener returns with a queued or running batch
- **THEN** the workspace shows the batch first and offers cancellation only while queued
- **WHEN** the batch is terminal
- **THEN** the uploader comes first and the latest available results remain downloadable below it

### Requirement: Theme and error navigation

The hosted workspace SHALL reuse the landing site's radial theme reveal and honor reduced-motion preferences.

#### Scenario: Unknown app route

- **WHEN** a visitor opens a URL outside the app and Clerk routes
- **THEN** the app shows the branded 404 page with a link home

#### Scenario: Return home from the header

- **WHEN** a visitor clicks the header logo
- **THEN** the app opens its root route and runs the normal session check before showing the workspace
