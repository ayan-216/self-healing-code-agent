"""Helpers for checking out remote repository commits for audit tasks."""

import os
import subprocess
import tempfile
from typing import Optional


def _run_git(args: list[str], cwd: Optional[str] = None) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        command = "git " + " ".join(args)
        raise RuntimeError(f"{command} failed: {detail or 'unknown git error'}")
    return result.stdout.strip()


def sync_repository(
    repo_url: str,
    repo_name: str,
    commit_sha: Optional[str] = None,
    cache_root: Optional[str] = None,
) -> str:
    """Clone or update a cached repository and return a local commit checkout.

    Fetching only the default branch misses commits pushed to other branches.
    Fetch the event's commit directly before checking it out. If Git cannot
    produce the requested local checkout, raise instead of returning the URL as
    though it were a filesystem path.
    """
    root = cache_root or os.path.join(tempfile.gettempdir(), "ci_agent_cache")
    safe_repo_folder = repo_name.replace("/", "_").replace("\\", "_")
    work_dir = os.path.join(root, safe_repo_folder)
    git_dir = os.path.join(work_dir, ".git")

    os.makedirs(root, exist_ok=True)
    if os.path.isdir(git_dir):
        _run_git(["remote", "set-url", "origin", repo_url], cwd=work_dir)
    else:
        if os.path.exists(work_dir) and os.listdir(work_dir):
            raise RuntimeError(
                f"Repository cache path exists but is not a Git checkout: {work_dir}"
            )
        _run_git(["clone", "--depth", "50", repo_url, work_dir])

    fetch_target = commit_sha if commit_sha and commit_sha != "head" else None
    if fetch_target:
        _run_git(["fetch", "--depth", "50", "origin", fetch_target], cwd=work_dir)
    else:
        _run_git(["fetch", "--depth", "50", "origin"], cwd=work_dir)

    if commit_sha and commit_sha != "head":
        try:
            _run_git(["cat-file", "-e", f"{commit_sha}^{{commit}}"], cwd=work_dir)
        except RuntimeError:
            if fetch_target == commit_sha:
                raise
            _run_git(["fetch", "--depth", "50", "origin", commit_sha], cwd=work_dir)
            _run_git(["cat-file", "-e", f"{commit_sha}^{{commit}}"], cwd=work_dir)
        _run_git(
            ["checkout", "--detach", "--force", commit_sha],
            cwd=work_dir,
        )
        checked_out_sha = _run_git(["rev-parse", "HEAD"], cwd=work_dir)
        if checked_out_sha != commit_sha:
            raise RuntimeError(
                f"Checked out {checked_out_sha}, expected webhook commit {commit_sha}"
            )
    else:
        _run_git(["checkout", "--detach", "--force", "FETCH_HEAD"], cwd=work_dir)

    return work_dir
