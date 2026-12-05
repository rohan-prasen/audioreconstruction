## ADDED Requirements

### Requirement: Preserve complete interactive banner frame

The interactive banner SHALL retain its complete rounded frame and logo in terminal scrollback after subsequent CLI output appears, provided the terminal has sufficient space for the displayed layout.

#### Scenario: Setup output follows the full-width banner

- **WHEN** `audioreconstructor setup` displays the full logo banner on a sufficiently wide interactive terminal and then displays its checklist
- **THEN** all logo rows and the entire bottom border remain visible above the checklist

#### Scenario: Static and compact banners remain complete

- **WHEN** the banner is displayed with motion disabled or in the compact layout on a sufficiently sized interactive terminal
- **THEN** its complete frame remains visible after subsequent output
