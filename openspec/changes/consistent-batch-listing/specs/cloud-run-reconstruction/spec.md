## ADDED Requirements

### Requirement: Consistent paginated job listings
All pages of a listing SHALL reflect one Firestore snapshot, be scoped to the authenticated owner, and exclude results expired at request time. A new listing SHALL observe later committed jobs. Invalid or expired continuation cursors SHALL be rejected.

#### Scenario: A job is created between pages
- **WHEN** a job is created after the first page and sorts before the cursor
- **THEN** it is absent from that snapshot but appears in a subsequent listing

#### Scenario: A job expires between pages
- **WHEN** a job has expired by the time its page is requested
- **THEN** it is excluded even if it was unexpired at the snapshot time
