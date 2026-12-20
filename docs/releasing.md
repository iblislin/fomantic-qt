# Releasing

Releases are cut by tag; `.github/workflows/publish.yml` does the rest.

1. Once, before the first release: register a **pending publisher** on PyPI (Account settings →
   Publishing → Add a new pending publisher) with PyPI project name `fomantic-qt`, owner
   `iblislin`, repository `fomantic-qt`, workflow `publish.yml`, environment `pypi`; and create
   the `pypi` environment in the GitHub repository settings (optionally with required
   reviewers). Trusted Publishing uses GitHub's OIDC token, so no PyPI token is stored as a
   secret.
2. Create a GitHub milestone with the version as its title, for example `0.8.0`. Assign to it
   each issue that the release must contain.
3. Set `version` in `pyproject.toml`, commit, then tag and push the tag:
   `git tag -a v0.1.0 -m 'fomantic-qt 0.1.0' && git push github v0.1.0`.
4. The workflow refuses a tag that differs from `v<version>`, builds the sdist and wheel once,
   checks that no relative link is left in their description (`tools/check_dist_description.py`;
   `pyproject.toml` rewrites README.md's links to `v<version>` URLs at build time, because PyPI
   cannot resolve them) and runs `twine check --strict`, attaches both to the GitHub release of
   the tag (creating it if needed), and publishes them to PyPI from the `pypi` environment.

A version number can be uploaded to PyPI only once; fix a bad release with a new version.

## The milestone gate

The `milestone-gate` job is the first job of the workflow. No build job starts before it passes.
It takes the version from the tag (`v0.8.0` gives `0.8.0`) and looks for the milestone with that
title. It looks at open and closed milestones.

| Case | Result |
|---|---|
| The milestone has an open issue | The run **fails**. The log lists each open issue (`#n title`) and the milestone URL. |
| The milestone has no open issue | The job passes. |
| No milestone has that title | The job passes with a **warning**. |
| The version is a pre-release (it contains `-`, for example `0.8.0-rc.1`) | The job passes with a notice. |

To fix a failed gate, close each open issue or move it to another milestone. Then run the failed
workflow again on GitHub (Actions, Re-run all jobs).

The last job, `milestone-close`, runs only when every other job succeeded. It closes the
milestone. It does nothing if the milestone is closed already or does not exist. You do not close
the milestone by hand.

Both jobs run `tools/release_milestone.py` (standard library and the `gh` CLI). To try it on your
own computer:

```
python tools/release_milestone.py check v0.8.0 --repo iblislin/fomantic-qt
python tools/release_milestone.py close v0.8.0 --repo iblislin/fomantic-qt --dry-run
```
