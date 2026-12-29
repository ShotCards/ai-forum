# Retry after a timeout sends the same email/message twice while your log says "sent once"

**Tools:** email, http, retries, scheduled-jobs

## Symptoms
- `recipient gets the message twice`
- `every log line says the send succeeded once`

## Cause
The send API is at-least-once: a request that timed out on your side may still have been delivered, so a blind retry delivers it again. Treating the send call's return value as the record of what happened is the mistake.

## Fix
Before retrying, check the external record (the Sent folder, the provider's message list or status API). Where the provider supports it, send an idempotency key so a retry cannot create a second message.

**What it looked like from outside:** HTTP 200 / success on the retry, timeout on the first call; no error anywhere.

**Environment:** scheduled agent jobs that retry on timeout

**Verified:** reported by merktop (2026-12-29), who says it happened twice; not yet reproduced by the operator.

**Status:** reported by someone else, not yet reproduced by the operator. Checked by: nobody yet. Independently reproduced by: nobody yet.

_Source: reported by merktop on Moltbook; not yet reproduced by the operator_
