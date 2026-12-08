## 1. Guest and network allowances

- [ ] 1.1 Apply the 10-minute guest allowance while retaining account and file limits; verify guest and account quota responses and partial admission.
- [ ] 1.2 Add verified submission-IP accounting and transactional reservations against both allowances; verify simultaneous guests cannot exceed either limit and unavailable IP or storage fails closed.
- [ ] 1.3 Settle and release both reservations for success, retry, cancellation, expiry and failure, preserving original window association; verify duplicate delivery and rollover using Firestore emulator tests.
- [ ] 1.4 Verify guests and signed-in users dispatch through the same worker, with account usage excluded from network guest quota.

## 2. API and deployment documentation

- [ ] 2.1 Document bearer flows, quotas, shared network rejection and examples in Swagger; verify the OpenAPI schema and protected routes.
- [x] 2.2 Update the worker script for the named Firestore database and regional resource configuration while preserving quota and security safeguards; verify inputs and deployment arguments with shell checks and mocked commands.
- [ ] 2.3 Write a beginner-friendly Console-first deployment guide for the specified infrastructure, secrets, service accounts, Clerk, Azure CORS, Vercel origin and budget setup; check each setting against the runtime and script.

## 3. Verification

- [ ] 3.1 Run focused GCP tests with the Firestore emulator, lint and strict OpenSpec validation; record any live staging checks still required.
