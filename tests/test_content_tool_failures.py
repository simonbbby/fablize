#!/usr/bin/env python3
"""Regression: the failure nudge fires only on machine-confirmed failure.

Covers the misfire reported in #11 / #14 and fixed by #15: detect_failure() used
to fall back to a text grep (FAILURE_RE) whenever the tool_response carried no
machine-readable status. Two ways that went wrong:

  - Bash payloads carry no exit_code at all, so the text guess was the ONLY
    signal — greps, log reads and remote runs that exited 0 but printed a benign
    "No such file or directory" / "failed" line were all reported as failures.
  - For Edit/Write the response text is the FILE ITSELF, so editing a doc with a
    "## Failed attempts" heading, a changelog line "fixed the failure", or a
    fixture containing "3 errors" was reported as a failed tool call.

After #15 the nudge fires only when explicit_status() is False (nonzero exit /
success:false). exit_success() keeps its text fallback for verification
bookkeeping, which is a separate concern from the nudge.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "gate"))

from parse_tool_result import detect_failure  # noqa: E402


def edit(content, tool="Edit"):
    return {"tool_name": tool, "tool_input": {"file_path": "/repo/notes.md"},
            "tool_response": {"content": content}}


def bash(stdout, **extra):
    return {"tool_name": "Bash", "tool_input": {"command": "run-something"},
            "tool_response": {"stdout": stdout, **extra}}


# (label, payload, expected_failure)
CASES = [
    # --- file content is not a command log ---
    ("edit: '## Failed attempts' heading", edit("## Failed attempts"), False),
    ("edit: prose 'documents a failure mode'", edit("documents a failure mode"), False),
    ("edit: 'probe reports 1 error, 0 warnings'", edit("probe reports 1 error, 0 warnings"), False),
    ("edit: changelog 'fixed the failure'", edit("- fixed the failure in the parser"), False),
    ("edit: 'error: ' inside a code sample", edit("example output:\nerror: cannot find module"), False),
    ("write: same content via Write", edit("## Failed attempts", tool="Write"), False),
    ("read: same content via Read", edit("build failed", tool="Read"), False),
    ("edit: clean content (control)", edit("all good here"), False),

    # --- a real failure still reports itself structurally ---
    ("edit: success=False", {
        "tool_name": "Edit", "tool_input": {"file_path": "/repo/a.py"},
        "tool_response": {"success": False, "error": "String to replace not found"}}, True),
    ("write: exit_code=1", {
        "tool_name": "Write", "tool_input": {"file_path": "/repo/a.py"},
        "tool_response": {"exit_code": 1}}, True),
    ("bash: nonzero exit", bash("2 failed, 3 passed", exit_code=1), True),

    # --- no machine-readable status => no nudge, however the output reads.
    #     Bash payloads carry no exit_code, so these are the everyday misfires. ---
    ("bash: grep output naming a missing file", bash("src/a.py: No such file or directory"), False),
    ("bash: log read containing 'error:'", bash("2026-07-14 error: upstream timeout"), False),
    ("bash: prints the word failed, exited 0", bash("build failed  <- text from a log we cat'd"), False),
    ("bash: traceback text with no status", bash("Traceback (most recent call last):"), False),
    ("bash: clean run", bash("5 passed in 0.31s", exit_code=0), False),
]


def main():
    bad = 0
    for label, payload, want in CASES:
        got = bool(detect_failure(payload))
        if got != want:
            bad += 1
            print(f"MISMATCH  expected_failure={want} got={got}  {label}")
    if bad:
        print(f"RESULT: {bad}/{len(CASES)} mismatches")
        return 1
    print(f"RESULT: all pass ({len(CASES)} checks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
