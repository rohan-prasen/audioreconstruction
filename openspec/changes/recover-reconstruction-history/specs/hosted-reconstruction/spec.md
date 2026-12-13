## ADDED Requirements

### Requirement: Recover available batches
The workspace SHALL show all active and unexpired batches for the current identity, with active work first and per-track outcomes and downloads. Signed-in accounts SHALL recover across devices; guests SHALL recover with their original browser identity. Guest and account work SHALL remain separate. Expired batches SHALL disappear and the empty state SHALL explain the 24-hour availability window.

#### Scenario: Return after sign-in
- **WHEN** a listener signs into the same account on a different device
- **THEN** the workspace shows all available batches and offers downloads for completed tracks

#### Scenario: Batch contains no completed tracks
- **WHEN** an unexpired batch failed or was canceled
- **THEN** the workspace displays its outcomes without offering unavailable downloads
