## ADDED Requirements

### Requirement: Isolate maintenance failures
Maintenance SHALL continue processing independent due records and categories after a failure, log failures, and return a retryable error if any part of the run failed. It SHALL preserve failed work for later retry and SHALL NOT delete an unexpired result.

#### Scenario: A cleanup operation fails
- **WHEN** one due item cannot be cleaned up
- **THEN** other independent due items are processed, the failed item remains eligible for retry, and the maintenance request reports a temporary failure

### Requirement: Bounded fair maintenance scans
Maintenance SHALL bound the number of records processed per category per invocation while advancing through due records across invocations and eventually revisiting failures.

#### Scenario: First page continually fails
- **WHEN** at least 64 earlier records fail repeatedly
- **THEN** subsequent invocations still reach later due records and later revisit failed records
