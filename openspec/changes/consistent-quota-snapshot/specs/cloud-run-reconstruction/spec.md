## ADDED Requirements

### Requirement: Consistent effective quota view
The quota endpoint SHALL calculate personal and network balances from one Firestore transaction snapshot. It SHALL return a temporary error if it cannot establish the client network identity or read the complete snapshot. Reading quota SHALL NOT change the balances or start a window.

#### Scenario: Concurrent reservation
- **WHEN** a reservation updates both balances while a quota request is reading them
- **THEN** the response reflects one consistent snapshot rather than a mixture of the balances before and after that reservation

#### Scenario: Network identity unavailable
- **WHEN** the service cannot determine the caller's trusted IP address
- **THEN** it returns a retryable error instead of reporting the personal balance as the effective balance
