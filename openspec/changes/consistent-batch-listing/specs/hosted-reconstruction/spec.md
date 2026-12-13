## ADDED Requirements

### Requirement: Discover changes across devices
The workspace SHALL refresh available batches periodically while visible and on return to focus, without overlapping history fetches. Active job polling SHALL continue independently.

#### Scenario: Another device submits a batch
- **WHEN** a batch is submitted after the current listing snapshot
- **THEN** a subsequent visible refresh discovers it without requiring a page reload
