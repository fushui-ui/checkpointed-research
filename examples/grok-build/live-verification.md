# Grok Build: live two-session verification

Date: 2026-12-06 (Asia/Shanghai). Used signed Grok Build CLI 2.0.13, authenticated by its normal device sign-in. The input was the two public GitHub API snapshots from the OSS Project Due Diligence example.

- Grok Build invocation A exited 0 and returned a CPython report.
- A separate local checkpoint CLI recorded A; verification selected pending unit B.
- Grok Build invocation B was started without resuming session A. It received a verified handoff and returned the Requests report. The CLI returned two distinct session identifiers; the identifiers are omitted.
- The local checkpoint CLI recorded B and returned completed (2/2).
- After a controlled source edit, local verification rejected the change with exit 2. The original source bytes were restored and verification passed again.

The Python harness invoked the checkpoint commands; model outputs were the reviews. No fresh private data or Grok credentials are included here.

## Session A result

I'll read `batch-a.md` only and return the short Markdown report from that snapshot.

**python/cpython** (`batch-a.md`) was pushed at 2026-12-05 UTC, is not archived, and shows no latest release, with 100+ commits in the last 30 days. Limitation: this read-only snapshot caps commit samples at 100 (a lower bound), and `releases/latest` can differ from a newer prerelease.

## Session B result

I'll read `verified-handoff.json` first and then only the pending evidence file it names.

Resumed unit: b

Repository: psf/requests. The latest release is v2.34.2 (2026-05-14).

Limitation: the 30- and 90-day commit counts are lower bounds because sampling stops at 100 events.

Evidence: [batch-b.md](batch-b.md).

## Review note

The Requests snapshot itself shows 3 commits in 90 days and 1 in 30 days and did not reach the 100-entry cap. Session B's sampling caveat is a limit of the collector, not evidence that these two counts were truncated.

