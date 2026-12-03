"""Claude Code hook: detect changes to docs/plan.md and ask Claude to run the
architecture-sync subagent.

Registered for UserPromptSubmit (catches manual edits made in the editor) and
PostToolUse on Write|Edit (catches edits Claude makes). It compares a SHA-256
of docs/plan.md with the last hash it saw, stored in .claude/state/. The first
run only records a baseline. A change is reported once, then the new hash is
stored.
"""

import hashlib
import json
import os
import pathlib
import sys


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        payload = {}

    root = pathlib.Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    plan = root / "docs" / "plan.md"
    state_dir = root / ".claude" / "state"
    state = state_dir / "plan.md.sha256"

    if not plan.is_file():
        return 0

    current = hashlib.sha256(plan.read_bytes()).hexdigest()
    previous = state.read_text(encoding="utf-8").strip() if state.is_file() else None

    if previous == current:
        return 0

    state_dir.mkdir(parents=True, exist_ok=True)
    state.write_text(current, encoding="utf-8")

    if previous is None:
        return 0  # first run: record the baseline only

    event = payload.get("hook_event_name") or "UserPromptSubmit"
    message = (
        "docs/plan.md has changed since the architecture docs were last synced. "
        "Use the Agent tool with subagent_type \"architecture-sync\" to update "
        "docs/architecture/ (and the Architecture section of CLAUDE.md if a key "
        "decision changed) so they match the plan. Then tell the user what it "
        "changed and anything it did not apply."
    )
    print(json.dumps({
        "systemMessage": "plan.md changed: asking Claude to sync the architecture docs",
        "hookSpecificOutput": {"hookEventName": event, "additionalContext": message},
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
