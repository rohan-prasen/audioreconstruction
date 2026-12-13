## Decisions

Obtain a server read timestamp, then use it for all pages of an owner-filtered listing. Carry the timestamp with the document cursor. A cursor has a bounded lifetime because Firestore historical reads are limited. Filter expiry at each request's current time, and retain existing ownership checks for individual jobs and downloads. Subsequent refreshes reveal changes made after the snapshot.

Refresh history periodically while visible and when returning to the window. Prevent overlapping refreshes and honor rate-limit backoff. Active jobs retain their faster status polling. Newly submitted local jobs remain visible while a history refresh is running.
