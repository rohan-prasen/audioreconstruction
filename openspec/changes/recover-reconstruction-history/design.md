## Decisions

List jobs using the authenticated owner derived by the API, not a client-provided owner. Paginate an owner-filtered Firestore query and filter expired jobs before returning public job metadata. Include existing job records. Keep object names and signed URLs private until an authorized download request.

The workspace retrieves all pages, tracks an active job using the existing polling behavior, and renders retained batches with per-track outcomes. Guest recovery uses the existing guest token and stays separate from account work. Downloads continue directly from Azure through short-lived read-only SAS URLs.

The existing retention and cleanup remain unchanged. Browsers may retain pending submission references for retry but need no stored job ID to discover jobs.
