import os
import stat
import shutil
import tempfile
from base64 import b64encode
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from git import Repo

from app.core.repository_urls import GITHUB_HOST, normalize_repository_url


T = TypeVar("T")


def with_cloned_repository(
    repo_url: str, operation: Callable[[Path], T], *, branch: str | None, github_token: str | None
) -> tuple[T, str | None]:
    url = normalize_repository_url(repo_url)
    config = {
        "protocol.allow": "never",
        "protocol.https.allow": "always",
        "http.followRedirects": "false",
        "http.sslVerify": "true",
        "credential.helper": "",
    }
    if github_token and url.startswith(f"https://{GITHUB_HOST}/"):
        credential = b64encode(f"x-access-token:{github_token}".encode()).decode("ascii")
        config[f"http.https://{GITHUB_HOST}/.extraHeader"] = f"Authorization: Basic {credential}"
    git_env = {
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_COUNT": str(len(config)),
    }
    for index, (key, value) in enumerate(config.items()):
        git_env[f"GIT_CONFIG_KEY_{index}"] = key
        git_env[f"GIT_CONFIG_VALUE_{index}"] = value

    temp_dir = Path(tempfile.mkdtemp(prefix="devpulse_"))
    git_repo: Repo | None = None
    try:
        clone_options = {"branch": branch} if branch else {}
        git_repo = Repo.clone_from(f"{url}.git", str(temp_dir), env=git_env, **clone_options)
        checked_out_branch = git_repo.active_branch.name if not git_repo.head.is_detached else branch
        return operation(temp_dir), checked_out_branch
    finally:
        if git_repo is not None:
            git_repo.close()
        shutil.rmtree(temp_dir, onerror=_force_remove_readonly)


def _force_remove_readonly(func: Callable[..., object], path: str, exc_info: object) -> None:
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass
