#!/usr/bin/env python3
"""Print the commit to deploy: the newest one on main whose tests passed.

Used by the deploy job in .github/workflows/tests.yml. ROADMAP.md R3.

The job used to ask Render for a deploy without naming a commit, so Render built
whatever main was at that moment, tested or not. Naming the job's own commit is
not enough either: merges close together finish out of order, and the last job to
run would put an older commit back. Every job choosing the newest tested commit
means the order they run in does not matter.

Needs a checkout with some history of main and GH_TOKEN with `checks: read`.
"""

import json
import subprocess
import sys

CHECK = "pytest (3.14)"
HOW_FAR_BACK = 30


def newest_passed(commits: list[str], passed) -> str | None:
    """The first of `commits`, newest first, for which `passed(commit)` is true."""
    return next((c for c in commits if passed(c)), None)


def commits_on_main() -> list[str]:
    """Main's own commits, newest first. First parents only: a branch's commits
    are in main's history too, and passed as something main has never been."""
    out = subprocess.run(
        ["git", "rev-list", "--first-parent", f"--max-count={HOW_FAR_BACK}", "origin/main"],
        check=True, capture_output=True, text=True).stdout
    return out.split()


def check_passed(repo: str, commit: str) -> bool:
    out = subprocess.run(
        ["gh", "api", f"repos/{repo}/commits/{commit}/check-runs?per_page=100"],
        check=True, capture_output=True, text=True).stdout
    return any(run["name"] == CHECK and run["conclusion"] == "success"
               for run in json.loads(out)["check_runs"])


def main() -> int:
    repo = sys.argv[1]
    target = newest_passed(commits_on_main(), lambda c: check_passed(repo, c))
    if not target:
        print(f"No commit in the last {HOW_FAR_BACK} on main has passed {CHECK!r}.", file=sys.stderr)
        return 1
    print(target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
