## Decisions

Use a read-only Firestore transaction for both quota record reads, avoiding write locks. Calculate the response from a single transaction snapshot without changing quota records or starting a window. Resolve the client IP before calculating quota; if it is unavailable return the existing retryable client identity error. Dependency and transaction failures remain retryable errors instead of returning a partial view. A snapshot describes its read time and can change immediately afterwards; admission remains the authoritative transactional check.
