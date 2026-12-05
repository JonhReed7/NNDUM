import re
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AfterValidator, Field

GITHUB_HOST = "github.com"
REPOSITORY_HOSTS = {GITHUB_HOST, "gitlab.com", "bitbucket.org"}
REPOSITORY_URL_ERROR = "Укажите HTTPS-ссылку на репозиторий GitHub, GitLab или Bitbucket."
PATH_COMPONENT = re.compile(r"[A-Za-z0-9_.-]+")


def normalize_repository_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    host = parsed.hostname
    parts = parsed.path.removesuffix("/").removeprefix("/").split("/")
    if (
        parsed.scheme != "https"
        or host not in REPOSITORY_HOSTS
        or parsed.netloc.lower() not in {host, f"{host}:443"}
        or parsed.query
        or parsed.fragment
        or len(parts) < 2
        or (host != "gitlab.com" and len(parts) != 2)
        or any(part in {".", ".."} or not PATH_COMPONENT.fullmatch(part) for part in parts)
    ):
        raise ValueError(REPOSITORY_URL_ERROR)
    parts[-1] = parts[-1].removesuffix(".git")
    if parts[-1] in {"", ".", ".."} or parts[-1].endswith(".git"):
        raise ValueError(REPOSITORY_URL_ERROR)
    return f"https://{host}/{'/'.join(parts)}"


RepositoryUrl = Annotated[str, Field(max_length=2048), AfterValidator(normalize_repository_url)]
