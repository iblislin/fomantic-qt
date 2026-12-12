# Releasing

Releases are cut by tag; `.github/workflows/publish.yml` does the rest.

1. Once, before the first release: register a **pending publisher** on PyPI (Account settings →
   Publishing → Add a new pending publisher) with PyPI project name `fomantic-qt`, owner
   `iblislin`, repository `fomantic-qt`, workflow `publish.yml`, environment `pypi`; and create
   the `pypi` environment in the GitHub repository settings (optionally with required
   reviewers). Trusted Publishing uses GitHub's OIDC token, so no PyPI token is stored as a
   secret.
2. Set `version` in `pyproject.toml`, commit, then tag and push the tag:
   `git tag -a v0.1.0 -m 'fomantic-qt 0.1.0' && git push github v0.1.0`.
3. The workflow refuses a tag that differs from `v<version>`, builds the sdist and wheel once,
   checks that no relative link is left in their description (`tools/check_dist_description.py`;
   `pyproject.toml` rewrites README.md's links to `v<version>` URLs at build time, because PyPI
   cannot resolve them) and runs `twine check --strict`, attaches both to the GitHub release of
   the tag (creating it if needed), and publishes them to PyPI from the `pypi` environment.

A version number can be uploaded to PyPI only once; fix a bad release with a new version.
