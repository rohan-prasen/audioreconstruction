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

### Requirement: Quota and file recovery

The workspace SHALL respect quota retry deadlines, refresh quota as tracked files change state, and display active quota reset countdowns.

#### Scenario: Rejected batch

- **WHEN** the API rejects all submitted files and returns individual reasons
- **THEN** the workspace shows each reason beside its file, including on retry after a reload

#### Scenario: Expired download

- **WHEN** the API reports the batch no longer exists during a download
- **THEN** the workspace explains what happened and clears the stale batch

### Requirement: Workspace feedback

The workspace SHALL keep its header and content inside the viewport and let overflowing content scroll in the workspace. Transient action feedback SHALL appear as toasts, while actionable errors stay near the relevant controls.

#### Scenario: Sign-in presentation

- **WHEN** a visitor opens the sign-in page or dialog
- **THEN** the app presents lowercase typography and respects reduced-motion preferences
