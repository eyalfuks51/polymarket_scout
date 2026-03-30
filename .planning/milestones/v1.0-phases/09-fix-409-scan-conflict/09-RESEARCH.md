# Phase 9: Fix 409 Scan Conflict UX - Research

**Researched:** 2026-03-29
**Domain:** TypeScript fetch error handling, React state management, Tailwind CSS
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **Error display style:** Inline red text below the scan button — no toast system, no new components. Auto-dismisses after 5 seconds. Button resets to enabled immediately on error (user can retry right away). Error text color: red-500 (#ef4444).
- **Error message content:** 409 conflict → "Scan already running". All other HTTP errors and network failures → "Scan failed". No status-specific messages for 500/network/etc.
- **Error scope:** Add a shared fetch wrapper in `client.ts` that throws on non-2xx responses — fixes all 8 endpoints, not just scan. Custom `ApiError` class extending `Error` with `status: number` property. `useScan` catches `ApiError` and checks `.status === 409` for the specific conflict message.

### Claude's Discretion
- How to handle React Query errors for non-scan endpoints (markets, portfolio, etc.) — pragmatic approach
- Whether to include the warning icon (⚠) in the error text or just colored text
- Exact CSS for the error text fade/disappear animation (if any)

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| API-06 | FastAPI serves POST /api/scan (trigger manual scan) | Backend already returns 409 with `{"detail": "Scan already running"}`. The fix is purely in the frontend client — `client.ts` must throw on non-2xx so the error reaches `useScan`. |
| DASH-04 | Dashboard displays performance chart (cumulative ROI over time) via Recharts | This req is already implemented (Phase 7). Phase 9 closes the gap that scan errors are silently swallowed — the dashboard must surface them visibly. |
</phase_requirements>

---

## Summary

This phase is a pure frontend bug fix with a clean, three-file scope: `client.ts`, `useScan.ts`, and `ScanButton.tsx`. The root cause is that the native `fetch()` API does not throw on HTTP error responses — it only rejects on network failure. Every endpoint in `client.ts` currently calls `.then(r => r.json())` without checking `r.ok`, so a 409 response is silently parsed as JSON (FastAPI returns `{"detail": "Scan already running"}`) and returned as if successful. The `useScan` catch block that already exists for 409 handling therefore never fires.

The fix has two stages. First, introduce an `ApiError` class and a `checkOk` wrapper in `client.ts` that inspects `response.ok` before calling `.json()` and throws an `ApiError` with the HTTP status attached when the response is non-2xx. Second, update `useScan` to expose an `error` string state alongside `scanning`, populate it from caught `ApiError` (409 → "Scan already running", else "Scan failed"), auto-clear it after 5 seconds, and reset `scanning` to `false` immediately. Third, update `ScanButton` to consume the `error` prop and render it as a `<p>` with `text-red-500` below the button.

React Query errors for non-scan GET endpoints are a Claude's Discretion area: the pragmatic approach is to do nothing extra — React Query already surfaces loading/error states per query and the dashboard handles them with `isLoading` guards. The shared `checkOk` wrapper in `client.ts` means those endpoints will now throw on non-2xx, which React Query will catch and expose through its own `isError`/`error` properties. No additional UI wiring is needed for this phase.

**Primary recommendation:** Add `ApiError` + `checkOk` to `client.ts`, thread `error`/`clearError` out of `useScan`, render inline red text in `ScanButton`.

---

## Standard Stack

### Core (already in project — no new dependencies)

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| React | 18.x | Component state (`useState`, `useEffect`) | Already used throughout dashboard |
| TypeScript | 5.x | `ApiError` class definition, type narrowing | Project language |
| Tailwind CSS v4 | 4.x | `text-red-500`, `text-xs`, spacing utilities | Project CSS approach — CSS-first, no config file |
| @tanstack/react-query | 5.x | GET endpoints use this; no changes needed | Already wired in `App.tsx` |

### No New Dependencies

This phase requires zero new npm packages. All building blocks are already present.

---

## Architecture Patterns

### Recommended Project Structure (no change)

```
dashboard/src/
├── api/
│   └── client.ts          # ADD: ApiError class + checkOk wrapper
├── hooks/
│   └── useScan.ts         # MODIFY: expose error state, catch ApiError
└── components/
    └── ScanButton.tsx     # MODIFY: render error text below button
```

### Pattern 1: Custom Error Class with Status Code

**What:** Extend the built-in `Error` class to carry the HTTP status code so callers can branch on it without parsing message strings.

**When to use:** Any time fetch errors need to be distinguishable by HTTP status in TypeScript.

**Example:**
```typescript
// client.ts — new ApiError class
export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}
```

### Pattern 2: Shared Fetch Wrapper (checkOk)

**What:** A one-line helper that inspects `response.ok` and throws `ApiError` before deserializing the body.

**When to use:** Wrap every `fetch()` call that currently does `.then(r => r.json())` directly — this is the single change that fixes all 8 endpoints.

**Example:**
```typescript
// client.ts — checkOk wrapper
async function checkOk(response: Response): Promise<Response> {
  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    try {
      const body = await response.json()
      if (typeof body?.detail === 'string') detail = body.detail
    } catch {
      // body not JSON — use status text
    }
    throw new ApiError(response.status, detail)
  }
  return response
}

// Updated endpoint (same pattern for all 8):
scan: (): Promise<{ run_id: string; status: string }> =>
  fetch(`${BASE}/scan`, { method: 'POST' }).then(checkOk).then((r) => r.json()),
```

### Pattern 3: Error State + Auto-Dismiss in useScan

**What:** Add `error: string | null` state to `useScan`. On `ApiError` catch, set the message and schedule `setTimeout(() => setError(null), 5000)`. Reset `scanning` to `false` immediately (before the timeout).

**When to use:** Short-lived inline error messages that self-clear without user interaction.

**Key implementation note — timeout cleanup:** Store the timeout ID in a `useRef` (alongside the existing `intervalRef`) and clear it on unmount to prevent setState-after-unmount.

**Example:**
```typescript
// useScan.ts additions
const [error, setError] = useState<string | null>(null)
const errorTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

// In cleanup useEffect:
if (errorTimerRef.current !== null) clearTimeout(errorTimerRef.current)

// In catch block:
} catch (err: unknown) {
  setScanning(false)
  const message =
    err instanceof ApiError && err.status === 409
      ? 'Scan already running'
      : 'Scan failed'
  setError(message)
  errorTimerRef.current = setTimeout(() => setError(null), 5000)
}

// Return value:
return { scanning, triggerScan, error }
```

### Pattern 4: Inline Error Text in ScanButton

**What:** Consume `error` from `useScan` and render a `<p>` tag with Tailwind classes below the button. Wrap button + error in a `<div>` with `flex-col` alignment.

**When to use:** Inline feedback adjacent to the triggering control — no modals, toasts, or new component files needed.

**Example:**
```tsx
// ScanButton.tsx
export function ScanButton() {
  const { scanning, triggerScan, error } = useScan()

  return (
    <div className="flex flex-col items-end gap-1">
      <button
        onClick={() => void triggerScan()}
        disabled={scanning}
        className="bg-blue-500 hover:bg-blue-600 text-white text-xs font-medium px-3 py-1.5 rounded transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
      >
        {scanning ? 'Scanning...' : 'Scan Markets'}
      </button>
      {error !== null && (
        <p className="text-red-500 text-xs">{error}</p>
      )}
    </div>
  )
}
```

### Anti-Patterns to Avoid

- **Checking `err.message` for "409" string:** Fragile — use `err instanceof ApiError && err.status === 409` instead.
- **Calling `response.json()` before checking `response.ok`:** Body consumption is one-shot; check status first.
- **Leaking setTimeout after unmount:** Always store timeout ID in a ref and clear it in the useEffect cleanup return.
- **Keeping `scanning = true` after an error:** Button stays disabled forever. Reset scanning immediately in the catch block.
- **Parsing the 409 `detail` field for message display:** The user decision locks the displayed string to "Scan already running" regardless of what the server returns — don't couple to backend text.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Toast/notification system | Custom toast component | — (not needed) | Decision locked: inline red text only |
| HTTP error abstraction | Complex retry/interceptor middleware | `checkOk` single function | Phase scope is minimal; all that's needed is throw-on-non-2xx |
| Animation for dismiss | Framer Motion or CSS keyframes | Plain `setTimeout` + conditional render | Decision locked: "auto-dismisses after 5 seconds" — no animation spec required |

---

## Common Pitfalls

### Pitfall 1: fetch() Does Not Throw on HTTP Errors

**What goes wrong:** Developer expects `catch` to fire on 409, but `fetch()` only rejects on network-level failures (DNS, timeout, CORS). HTTP 4xx/5xx responses resolve successfully with `response.ok === false`.

**Why it happens:** This is intentional `fetch()` design — it separates network errors from HTTP errors.

**How to avoid:** Always check `response.ok` (or `response.status`) before calling `.json()`. The `checkOk` wrapper does this once for all endpoints.

**Warning signs:** A catch block exists but never executes on 409; the button freezes (scanning stays true) when a conflict occurs.

### Pitfall 2: Double Response Body Consumption

**What goes wrong:** `checkOk` calls `response.json()` to read the error detail, then the `.then(r => r.json())` in the chain tries to read the already-consumed body — throws "body used already".

**Why it happens:** `Response.body` is a ReadableStream — it can only be read once.

**How to avoid:** In `checkOk`, only call `response.json()` on the error path (when `!response.ok`). The success path returns the original `Response` object unread, letting the downstream `.then(r => r.json())` consume it normally.

### Pitfall 3: Existing `useScan` Inner Try/Catch Masking Errors

**What goes wrong:** `useScan` has a nested try/catch around `api.scan()` that catches errors and calls `setScanning(false)` without setting error state — the outer catch never sees 409.

**Why it happens:** The inner catch was added as a stub for future 409 handling but doesn't yet expose error state. After the fix, the inner catch should be collapsed into the outer catch to avoid silent swallowing.

**How to avoid:** Remove the inner try/catch around `api.scan()`. Let `ApiError` propagate to the single outer catch which handles all error cases.

### Pitfall 4: React Query GET Endpoints and ApiError

**What goes wrong:** After adding `checkOk` to all 8 endpoints, React Query's `useQuery` hooks for GET endpoints will now throw `ApiError` on non-2xx. If nothing handles this, unhandled promise rejections or React error boundaries fire.

**Why it happens:** React Query catches thrown errors automatically and stores them in `query.error` — this is actually the correct behavior.

**How to avoid:** Nothing extra needed. React Query already handles thrown errors gracefully — it retries (by default 3 times), then sets `isError: true` on the query. The existing `isLoading` guards in App.tsx render `'--'` during error states. This is the pragmatic approach per Claude's Discretion.

---

## Code Examples

### Current Bug (no error checking)

```typescript
// Source: dashboard/src/api/client.ts (current — broken)
scan: (): Promise<{ run_id: string; status: string }> =>
  fetch(`${BASE}/scan`, { method: 'POST' }).then((r) => r.json()),
  // ^^ 409 response resolves here — r.json() returns {"detail": "Scan already running"}
  // useScan sees run_id = undefined, status = undefined — freezes
```

### Backend 409 Response Shape

```python
# Source: scout/api/routes.py line 91-92
if _scan_state["running"]:
    raise HTTPException(status_code=409, detail="Scan already running")
# FastAPI serializes this as: {"detail": "Scan already running"}
```

### Current useScan Inner Catch (stub that doesn't fire)

```typescript
// Source: dashboard/src/hooks/useScan.ts lines 33-43 (current)
} catch (err: unknown) {
  // Handle 409 conflict (scan already running)
  const error = err as { status?: number; message?: string }
  if (error?.status === 409) {
    // Never reached — fetch() doesn't throw on 409
    setScanning(false)
    return
  }
  throw err
}
```

### Tailwind Red Color in Use

```tsx
// Source: existing dashboard components
// red-500 (#ef4444) already used for negative P&L values — consistent
className="text-red-500"
```

---

## State of the Art

| Old Approach | Current Approach | Impact |
|--------------|-----------------|--------|
| Axios (throws on non-2xx by default) | Native `fetch()` (must check `response.ok` manually) | Projects migrating to native fetch need explicit error checking — common oversight |
| Toast libraries (react-hot-toast, sonner) | Inline error text | Acceptable for single-button errors; toasts needed when errors come from multiple sources |

---

## Open Questions

1. **Warning icon in error text**
   - What we know: Decision is Claude's Discretion — "⚠ Scan already running" vs plain "Scan already running"
   - What's unclear: Whether the icon adds clarity or visual noise at `text-xs` size
   - Recommendation: Omit the icon. At `text-xs` the ⚠ character renders poorly cross-platform. Plain colored text is sufficient for the trading terminal aesthetic.

2. **Fade animation on error dismiss**
   - What we know: Claude's Discretion — "exact CSS for error text fade/disappear animation (if any)"
   - What's unclear: Whether a CSS transition adds meaningfully to the UX
   - Recommendation: No animation. Conditional render (`{error !== null && <p>...`)  with instant mount/unmount is simplest and consistent with the existing component style. Tailwind v4 transition utilities could add `transition-opacity` if desired later.

3. **React Query error handling for GET endpoints post-fix**
   - What we know: After `checkOk` wraps all endpoints, failed GETs will throw to React Query
   - What's unclear: Whether the project wants per-query error UI
   - Recommendation: Leave unchanged. React Query's default 3-retry behavior handles transient failures. The `isLoading` guards in App.tsx already render `'--'` for undefined data. No additional wiring needed in this phase.

---

## Sources

### Primary (HIGH confidence)
- Direct code inspection: `dashboard/src/api/client.ts` — confirmed all 8 endpoints use `.then(r => r.json())` without `response.ok` check
- Direct code inspection: `dashboard/src/hooks/useScan.ts` — confirmed inner catch exists but never fires because `fetch()` doesn't throw on 409
- Direct code inspection: `scout/api/routes.py` lines 91-92 — confirmed backend raises `HTTPException(409, "Scan already running")`
- Direct code inspection: `dashboard/src/components/ScanButton.tsx` — confirmed current interface is `{ scanning, triggerScan }` only
- MDN Web API: `fetch()` specification — `fetch()` only rejects on network failures, not HTTP errors; `response.ok` is `true` for status 200-299

### Secondary (MEDIUM confidence)
- React Query v5 docs: Query error handling — errors thrown in `queryFn` are caught by React Query, stored in `query.error`, trigger retries per `retry` config (default 3)

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new libraries, all existing
- Architecture: HIGH — direct code inspection of all three files to be modified
- Pitfalls: HIGH — root cause confirmed by reading actual source; fetch() behavior is well-documented

**Research date:** 2026-03-29
**Valid until:** 2026-04-28 (stable — no external API dependencies, pure frontend change)
