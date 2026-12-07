## ADDED Requirements

### Requirement: Independent inference packages
The workspace SHALL provide the pre-PR #95 Modal API as `audioreconstruction-api` and the Cloud Run ONNX implementation as `audioreconstruction-gcp`, with independent Python imports.

#### Scenario: Both packages are installed
- **WHEN** the workspace is synchronized
- **THEN** `api.app` and `gcp.app` are independently importable.

### Requirement: Cloud Run scaling
The Cloud Run deployment command SHALL set the maximum instance count to two.

#### Scenario: Cloud Run is deployed using the documented command
- **WHEN** the deployment command is run
- **THEN** it includes `--max=2`.
