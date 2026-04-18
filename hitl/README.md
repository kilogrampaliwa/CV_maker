# hitl — Human-in-the-Loop Manager

`HITLManager` presents decisions to the user in the terminal and waits for approval
before the pipeline proceeds with expensive or data-modifying operations.

---

## When HITL fires

| Step | Prompt |
|------|--------|
| Universal CV accepted | Review summary, approve before category generation starts |
| CV verifier — critical concern | Show claim vs. notes, ask if it's a real issue |
| CV verifier — missing data | Ask user directly for the correct value |
| Unresolved issues after verify | Ask whether to stop and regenerate |
| Contact info | Ask for name, email, phone at the very end |

## When HITL is skipped

- Cheap/free model calls for few tokens (scoring, quick extraction)
- Operations that follow already-confirmed rules (e.g. sidebar reuse)

---

## API

```python
hitl.confirm(message, default=False)
    # Simple yes/no. Returns True if approved.
    # default=False means Enter → No (safe default).

hitl.confirm_with_note(message, default=False)
    # Yes/no; only if yes, optionally asks for a correction note.
    # Returns (approved: bool, note: str).

hitl.review_list(title, items, display_keys, action_label)
    # Shows a numbered list and asks for confirmation to proceed.

hitl.review_item(title, data, action_label)
    # Shows a single dict and asks for confirmation.

hitl.guarded(action, message, *args, skip_hitl=False, **kwargs)
    # Wraps a callable — calls it only if user approves.
```

---

## Extending

To add a new HITL checkpoint, call `hitl.confirm()` or `hitl.confirm_with_note()`
before the relevant operation. Pass `skip_hitl=True` to `guarded()` for operations
that are too cheap or routine to warrant interrupting the user.
