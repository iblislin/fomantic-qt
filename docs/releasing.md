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
3. Do the application check (see below). Do not tag when it fails.
4. Set `version` in `pyproject.toml`, commit, then tag and push the tag:
   `git tag -a v0.1.0 -m 'fomantic-qt 0.1.0' && git push github v0.1.0`.
5. The workflow refuses a tag that differs from `v<version>`, builds the sdist and wheel once,
   checks that no relative link is left in their description (`tools/check_dist_description.py`;
   `pyproject.toml` rewrites README.md's links to `v<version>` URLs at build time, because PyPI
   cannot resolve them) and runs `twine check --strict`, attaches both to the GitHub release of
   the tag (creating it if needed), and publishes them to PyPI from the `pypi` environment.

A version number can be uploaded to PyPI only once; fix a bad release with a new version.

## The application check

The tests of the library do not see each fault that a new version causes in an application. Before
0.15.0, all tests passed, but an application crashed: its subclass called a private name that the new
version did not have. An override that raises during a layout can crash the process, and then no
message shows the cause.

Use a real application that has subclasses of the components, for example WhisperNib.

1. Put the new version on `PYTHONPATH` in front of the installed one.
2. Print `fomantic_qt.__file__` to make sure that the application uses the new version.
3. Fill the application with data, so that each list has rows and each queue has items.
4. Run `ulimit -c 0` in the shell.
5. Open each page and each window. Change the page, the size of the window and the error state.
6. Do the same with the last released version.
7. Compare the geometry, the size hints and the pictures of all widgets at the scales 1.0, 1.25 and
   1.5.
8. Compare the time of the page changes.

The result must be:

- The process ends normally with the new version.
- No exception leaves an override. When the process crashes, register a callback for
  `sys.monitoring.events.PY_UNWIND`. It writes each exception before PySide gets it. Read the first
  one that is not a `GeneratorExit`.
- The CHANGELOG explains each difference in the geometry.

Then search the application for each private name that the new version does not have. Keep such a name,
or tell the application to change.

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
