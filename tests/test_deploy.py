"""What is deployed is what was tested, and the server says which commit it is. ROADMAP.md R3."""

import re
import subprocess
import sys
from pathlib import Path

from starlette.testclient import TestClient

from lismore_da_mcp.transport import build_http_app

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import deploy_target  # noqa: E402

WORKFLOW = (ROOT / ".github/workflows/tests.yml").read_text()


def _names(text):
    return {re.split(r"[<>=\[;~! ]", line.strip(), maxsplit=1)[0].lower()
            for line in text.splitlines() if re.match(r"\s*[a-zA-Z]", line)}


class TestWhichCommit:
    def test_the_newest_that_passed(self):
        assert deploy_target.newest_passed(["c", "b", "a"], {"a", "b"}.__contains__) == "b"

    def test_none_is_none_not_the_newest(self):
        assert deploy_target.newest_passed(["c", "b"], lambda _: False) is None

    def test_a_branch_commit_is_never_offered(self, tmp_path, monkeypatch):
        """A branch's own commits pass as something main has never been."""
        def git(*args):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                           cwd=tmp_path, check=True, capture_output=True)
        git("init", "-b", "main")
        git("commit", "--allow-empty", "-m", "one")
        git("checkout", "-b", "side")
        git("commit", "--allow-empty", "-m", "on the branch")
        git("checkout", "main")
        git("merge", "--no-ff", "-m", "merge", "side")
        git("update-ref", "refs/remotes/origin/main", "main")
        monkeypatch.chdir(tmp_path)
        subjects = [subprocess.run(["git", "log", "-1", "--format=%s", c], check=True, cwd=tmp_path,
                                   capture_output=True, text=True).stdout.strip()
                    for c in deploy_target.commits_on_main()]
        assert subjects == ["merge", "one"]

    def test_the_check_it_looks_for_is_the_one_ci_runs(self):
        job, version = re.fullmatch(r"(\w+) \((.+)\)", deploy_target.CHECK).groups()
        assert f"\n  {job}:\n" in WORKFLOW
        assert f'python-version: ["{version}"]' in WORKFLOW


class TestTheServerSaysWhichCommit:
    def test_on_render(self, monkeypatch):
        monkeypatch.setenv("RENDER_GIT_COMMIT", "abc123")
        body = TestClient(build_http_app()).get("/version").json()
        assert body["commit"] == "abc123"
        assert body["search_index"] in ("present", "absent")

    def test_elsewhere_it_does_not_guess(self, monkeypatch):
        monkeypatch.delenv("RENDER_GIT_COMMIT", raising=False)
        assert TestClient(build_http_app()).get("/version").json()["commit"] is None

    def test_the_deploy_checks_it(self):
        assert "/version" in WORKFLOW
        assert "commitId" in WORKFLOW


class TestTheVersionsAreTheSame:
    def test_ci_and_render_install_from_one_file(self):
        assert "-c constraints.txt" in (ROOT / "requirements.txt").read_text().splitlines()
        assert 'pip install -e ".[dev]" -c constraints.txt' in WORKFLOW

    def test_every_direct_dependency_is_pinned(self):
        pinned = _names((ROOT / "constraints.txt").read_text())
        assert _names((ROOT / "requirements.txt").read_text()) <= pinned
        assert {"pytest", "pyright", "ruff"} <= pinned

    def test_a_pin_is_exact(self):
        lines = [line for line in (ROOT / "constraints.txt").read_text().splitlines()
                 if line and not line.startswith("#")]
        assert all(re.fullmatch(r"[A-Za-z0-9_.-]+==[A-Za-z0-9.]+", line) for line in lines)
