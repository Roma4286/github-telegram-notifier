GITHUB_URL = "https://github.com"


def parse_repo_url(url: str) -> str:
    """https://github.com/Owner/Repo.git/ -> owner/repo

    GitHub owner and repository names are case-insensitive, so the result
    is lowercased to give one canonical form per repository.
    """
    path = url.strip().rstrip("/").removesuffix(".git")
    _, found, full_name = path.partition("github.com/")
    owner, _, repo = full_name.partition("/")
    if not found or not owner or not repo or "/" in repo:
        raise ValueError(f"Not a GitHub repository URL: {url!r}")
    return f"{owner}/{repo}".lower()


def normalize_repo_url(url: str) -> str:
    """Any form of a repository URL -> https://github.com/owner/repo"""
    return f"{GITHUB_URL}/{parse_repo_url(url)}"
