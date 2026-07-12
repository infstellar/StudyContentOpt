# Reader Friction Patterns

Use these patterns to diagnose local comprehension problems without inflating a reply.

| Pattern | Detection signal | Repair |
| --- | --- | --- |
| Missing context | A statement depends on a file, state, prior decision, or system boundary the reader has not seen. | Add the smallest prerequisite fact immediately before the dependent statement. |
| Unexplained terminology | An internal name, acronym, status, or component appears before its reader-relevant meaning is clear. | Define it at first use in plain language, or replace it with the behavior the reader cares about. |
| Causal gap | The reply jumps from observation to conclusion, fix, or impact without the connecting mechanism. | Add the missing cause-and-effect link, keeping evidence distinct from inference. |
| Abstract claim | Words such as "robust," "handled," "improved," or "works" do not reveal observable behavior. | State what the system now does, under which condition, and what the user will observe. |
| Excessive density | A sentence or paragraph carries several facts, branches, caveats, and actions at once. | Separate the outcome, supporting cause, exceptions, and action into a progressive reading order. |
| Misplaced emphasis | Investigation details lead while the outcome, impact, limits, or required action arrives late. | Move the reader-relevant result first and keep supporting detail subordinate. |

## Repair Rules

- Repair friction in place; do not leave a confusing statement and explain it later.
- Replace evaluative adjectives with concrete behavior whenever behavior carries the meaning.
- Preserve caveats, uncertainty, risks, and material conditions while simplifying presentation.
- Match the reader's known level; explain repository internals only when they affect the conclusion or action.
- Use progressive detail: outcome first, then cause, impact or limits, action, and only then supporting implementation detail.

## Before and After

### Provider 429 fallback

**Verified facts**

- A provider 429 triggers the lower-quality fallback.
- The fallback lets the course continue.
- The user does not need to act for a 429.
- Authentication failures still stop processing and require checking the provider key and permissions.

**Before**

A provider 429 uses the lower-quality fallback. Authentication failures stop processing.

**After**

Courses can now continue when the image provider returns a normal 429 rate-limit response: the system falls back to a lower-quality image path instead of stopping the course. No user action is needed for those 429 responses. Authentication failures still stop processing; if that happens, check the provider key and its permissions.

### Refresh stale material

**Verified facts**

- The edited overlay is already saved.
- Refresh showed old content because reads preferred the original source.
- The fix makes reads prefer the overlay.
- The user does not need to submit the edit again.

**Before**

The overlay was saved, but refresh showed original source content because reads preferred it. Reads now prefer the overlay.

**After**

Your edited overlay was already saved, so you do not need to submit it again. Refresh showed the old content because reads preferred the original source over the saved overlay. The read priority now prefers the overlay, so subsequent refreshes show the saved edit.

## Red Flags

- Process appears before the result.
- A reader-facing reply uses terms the reader cannot infer.
- The reasoning skips a causal link.
- A final paragraph explains an earlier sentence instead of repairing that sentence.
- The reply keeps getting longer while impact, limits, or required action remain unclear.
