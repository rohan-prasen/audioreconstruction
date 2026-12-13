## ADDED Requirements

### Requirement: List owned available jobs
The API SHALL provide a paginated listing of the caller's active and unexpired jobs, including jobs created before this feature. It SHALL exclude expired jobs and other owners' records and SHALL return only public job metadata, not storage object names or download URLs.

#### Scenario: Recover existing jobs
- **WHEN** an authenticated owner lists jobs from a new device
- **THEN** all pages include their active and unexpired jobs and exclude other owners' jobs and expired jobs

#### Scenario: Collect a result
- **WHEN** an owner requests a completed file's download
- **THEN** the existing ownership check and short-lived direct Azure download remain in effect
