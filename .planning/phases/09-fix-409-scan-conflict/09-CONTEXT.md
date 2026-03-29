# Phase 9: Fix 409 Scan Conflict UX - Context

**Gathered:** 2026-03-29
**Status:** Ready for planning

<domain>
## Phase Boundary

Surface HTTP error responses (especially 409 conflicts) to the dashboard UI so the scan button shows a meaningful error instead of silently freezing. Fix the root cause in client.ts (no error checking on fetch responses) and update useScan/ScanButton to display errors.

</domain>

<decisions>
## Implementation Decisions

### Error Display Style
- Inline red text below the scan button — no toast system, no new components
- Auto-dismisses after 5 seconds
- Button resets to enabled immediately on error (user can retry right away)
- Error text color: red-500 (#ef4444) — consistent with existing loss/error colors

### Error Message Content
- 409 conflict: "Scan already running" — technical/concise, matches trading terminal aesthetic
- All other HTTP errors and network failures: "Scan failed" — generic fallback, check server logs for details
- No status-specific messages for 500/network/etc.

### Error Scope — All Endpoints
- Add a shared fetch wrapper in client.ts that throws on non-2xx responses — fixes all 8 endpoints, not just scan
- Custom `ApiError` class extending Error with `status: number` property — typed, callers can branch on status code
- useScan catches ApiError and checks `.status === 409` for the specific conflict message

### Claude's Discretion
- How to handle React Query errors for non-scan endpoints (markets, portfolio, etc.) — pragmatic approach
- Whether to include the warning icon (⚠) in the error text or just colored text
- Exact CSS for the error text fade/disappear animation (if any)

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `ScanButton.tsx` — minimal component, easy to extend with error text below button
- `useScan.ts` — already has a catch block structure for 409, just needs the error to actually reach it
- `client.ts` — all 8 endpoints follow identical `.then(r => r.json())` pattern, easy to refactor with shared wrapper

### Established Patterns
- React Query (`useQueryClient`) for data fetching — invalidates queries on scan complete
- `useRef` for interval tracking in useScan — cleanup on unmount
- Tailwind utility classes for all styling — red-500 already used for loss P&L values

### Integration Points
- `client.ts` fetch wrapper affects all API consumers (React Query hooks + useScan)
- `ScanButton.tsx` currently only consumes `{ scanning, triggerScan }` from useScan — needs to also consume error state
- Backend returns `{"detail": "Scan already running"}` on 409 — wrapper should parse this

</code_context>

<specifics>
## Specific Ideas

No specific requirements — open to standard approaches

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 09-fix-409-scan-conflict*
*Context gathered: 2026-03-29*
