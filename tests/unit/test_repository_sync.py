import subprocess

import pytest

from src.tasks.repository_sync import sync_repository


def _git(*args, cwd=None):
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise AssertionError(result.stderr.strip())
    return result.stdout.strip()


def _create_remote_with_main(tmp_path):
    remote = tmp_path / "remote.git"
    source = tmp_path / "source"
    _git("init", "--bare", "--initial-branch=main", str(remote))
    _git("init", "--initial-branch=main", str(source))
    _git("config", "user.name", "Audit Test", cwd=source)
    _git("config", "user.email", "audit-test@example.invalid", cwd=source)
    (source / "README.md").write_text("base commit\n", encoding="utf-8")
    _git("add", "README.md", cwd=source)
    _git("commit", "-m", "base commit", cwd=source)
    _git("remote", "add", "origin", str(remote), cwd=source)
    _git("push", "origin", "main", cwd=source)
    return remote, source


def test_sync_checks_out_commit_from_non_default_branch(tmp_path):
    remote, source = _create_remote_with_main(tmp_path)
    repo_url = str(remote)
    cache_root = str(tmp_path / "cache")

    initial_sha = _git("rev-parse", "HEAD", cwd=source)
    work_dir = sync_repository(
        repo_url,
        "owner/repo",
        initial_sha,
        cache_root=cache_root,
    )

    _git("checkout", "-b", "feature/audit-sync", cwd=source)
    (source / "feature.txt").write_text("branch commit\n", encoding="utf-8")
    _git("add", "feature.txt", cwd=source)
    _git("commit", "-m", "feature commit", cwd=source)
    feature_sha = _git("rev-parse", "HEAD", cwd=source)
    _git("push", "origin", "feature/audit-sync", cwd=source)

    synced_dir = sync_repository(
        repo_url,
        "owner/repo",
        feature_sha,
        cache_root=cache_root,
    )

    assert synced_dir == work_dir
    assert _git("rev-parse", "HEAD", cwd=synced_dir) == feature_sha
    assert (tmp_path / "cache" / "owner_repo" / "feature.txt").read_text(
        encoding="utf-8"
    ) == "branch commit\n"


def test_sync_raises_when_requested_commit_cannot_be_fetched(tmp_path):
    remote, _ = _create_remote_with_main(tmp_path)

    with pytest.raises(RuntimeError, match="git fetch"):
        sync_repository(
            str(remote),
            "owner/repo",
            "f" * 40,
            cache_root=str(tmp_path / "cache"),
        )
