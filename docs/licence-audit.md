# Licence and privacy audit before going public

Date: 2026-12-09. Scope: every file tracked at `main` (`7c1cbc4`, 386 files), every file
ever added in the history of every local and `github/*` ref (3,867 paths, 144 commits), and
the commit metadata. Purpose: decide what may stay when the repository is made public and
what goes into the PyPI wheel `fomantic-qt`. This document records findings and
recommendations only; nothing was deleted.

## Verdict

The `main` branch can be made public as it stands; no finding on `main` needs a history
rewrite. Two things must be decided before the visibility switch (items 1 and 2 of the
must-fix list), both about the **`review-page` branch**, not about `main`. Everything else is
an improvement, not a blocker.

## Must fix before going public

1. **`review-page` branch carries Font Awesome renders without attribution.** The branch
   (local and `github/review-page`, head `84c6d6a`) holds 3,474 screenshots under
   `review/img/` (18.4 MiB). The browser side of the `icon` (68 files), `statistic`, `step`,
   `feed`, `breadcrumb` and other icon-bearing pairs is Chromium drawing Fomantic's `icons`
   font, which is Font Awesome Free: its icon artwork is CC BY 4.0
   (`reference/node_modules/fomantic-ui/src/themes/default/assets/fonts/LICENSE_icons.txt`,
   line 13). Publishing those PNGs needs a CC BY 4.0 attribution the branch does not carry.
   **Fix (no rewrite of `main` needed):** delete the `review-page` branch locally and on
   GitHub before the switch (`git push github --delete review-page`), or keep it but add an
   attribution file to it. Making the repository public publishes every branch, so the branch
   cannot be left as is. Deleting the branch leaves its objects unreachable; GitHub may still
   serve them by sha until garbage-collected, so if the renders must never be public, delete
   the branch *before* the switch, never after.
2. **Decide what else on `review-page` should be public.** `tools/review_page.py`,
   `tests/test_review_page.py` and `review/README.md` exist only on that branch. They are
   the maintainer's own work and raise no licence issue; the decision is only whether that
   branch is part of the public project. Covered by the same fix as item 1.

## Should fix (no history rewrite; fix in a normal commit)

3. `docs/spike-report.md:46` prints an absolute local path
   (`/home/<user>/git/fomantic-qt/report/index.html`). It reveals only the local account name,
   which matches no secret; replace it with `report/index.html`. It is in history too, which
   does not justify a rewrite.
4. `README.md` line 2-3 claims "PySide6 first, PyQt6 via `qtpy`". The package imports
   `PySide6` directly in every module (no `qtpy` import anywhere); PyQt6 is not supported.
   Correct the claim before publishing to PyPI, where it would read as a promise.
5. `README.md` line 7 "Not published; local repository." becomes false with the first
   release; the packaging commit updates it.
6. The commit trailers carry `Claude-Session: https://claude.ai/code/session_…` links
   (two distinct sessions, 38 commits). They are not credentials (the pages need the owner's
   login), but they do disclose that the sessions exist. Acceptable as is; listed so the
   decision is conscious. Removing them would need a history rewrite, which is not
   recommended for this.

## Inventory of third-party files

Paths are those at `7c1cbc4`. The packaging commit that follows this audit moved
`fonts/lato/`, `fonts/fomantic/` and `images/fomantic/` to `fomantic_qt/assets/fonts/lato/`,
`fomantic_qt/assets/fonts/fomantic/` and `fomantic_qt/assets/images/fomantic/`, and `NOTICE`
with them.

Every non-maintainer file tracked at `main`, with its origin, licence (the licence text it
ships with), whether it may be public, whether it belongs in the wheel, and the NOTICE text it
needs. "NOTICE ✓" means the current `NOTICE` already carries an adequate entry.

| Files | Origin | Licence (file cited) | Public repo | Wheel | NOTICE |
|---|---|---|---|---|---|
| `fonts/lato/FQTLatin-{Regular,Bold,Italic}.ttf` (0.3.1; 0.3.0 shipped `LatoLatin-*.woff2`, byte-identical to Fomantic's, 2026-12-09) | Fomantic-UI 2.9.4 `dist/themes/default/assets/fonts/LatoLatin-*.woff2`, decoded to TrueType by `tools/vendor_lato.py` (sources pinned by sha256; Qt on Windows cannot load WOFF2). **A Modified Version** (OFL: a format conversion is a modification): only the `name` table differs — `--verify` compares the other 17 tables byte for byte with the decoded WOFF2 (0 differ) — and the family is renamed "FQT Latin" so that the Reserved Font Name "Lato" is not used as a font name (name IDs 1, 3, 4, 6; `tests/test_fonts.py` asserts no ID 1/2/3/4/6/16/17/21/22 contains "lato"). The copyright (IDs 0, 13), licence (14), trademark, designer and vendor records are kept verbatim; ID 10 states the modification | SIL OFL 1.1 with Reserved Font Name "Lato" — `fonts/lato/LICENSE_Lato.txt` (byte-identical to Fomantic's `LICENSE_Lato.txt`) | yes (OFL §2: redistribution with the licence; may not be sold by itself) | **yes** (runtime: `fonts.load_fonts`) | ✓ — states the modification and the rename; must move with the files |
| `fonts/fomantic/Checkbox.ttf` (0.25.1; before that `Checkbox.woff`, the decoded file itself) | decoded from the data URI in Fomantic-UI 2.9.4 `dist/components/checkbox.css` and unpacked from WOFF to TrueType by `tools/vendor_checkbox.py` (source pinned by sha256; Qt on Windows does not load WOFF); each table is byte-identical (`tests/test_checkbox_assets.py`); font family "Checkbox" | MIT, as part of Fomantic-UI (`checkbox.css` header; `fomantic-ui/LICENSE.md`) | yes | **yes** (runtime: `checkbox.py`) | ✓ (Fomantic section) |
| `images/fomantic/divider-horizontal.png` | decoded from the data URI in Fomantic-UI 2.9.4 `dist/components/divider.css` | MIT, as part of Fomantic-UI | yes | **yes** (runtime: `divider.py`) | ✓ (Fomantic section) |
| `fomantic_qt/icons/phosphor/**/*.svg` (40 files) | `@phosphor-icons/core` 2.1.1, `assets/{regular,thin,fill}/`, unmodified | MIT — `fomantic_qt/icons/phosphor/LICENSE` (Copyright (c) 2023 Phosphor Icons) | yes | **yes** (runtime: `icon.py`, `rating.py`) | ✓ |
| `fomantic_qt/noto/emoji/NotoEmoji-subset.ttf` | `google/fonts` `ofl/notoemoji/NotoEmoji[wght].ttf` @ `b979dba`, instanced and subset by `tools/vendor_noto.py` (a Modified Version) | SIL OFL 1.1, no RFN — `fomantic_qt/noto/emoji/OFL.txt` | yes (OFL §3: a Modified Version stays OFL; no RFN to rename around) | **yes** (runtime: `emoji.py`); see recommendation R2 | ✓ |
| `fomantic_qt/noto/flags/*.png` (10 files) | bitmaps read from `googlefonts/noto-emoji` `2D/fonts/NotoColorEmoji-flagsonly.ttf` @ tag `v2026-09-24-unicode18_0` | SIL OFL 1.1 — `fomantic_qt/noto/flags/LICENSE_NotoColorEmoji.txt`; artwork public domain per `LICENSE_region-flags.txt` | yes | **yes** (runtime: `flag.py`); see R2 | ✓ |
| `reference/{VERSION,package.json,package-lock.json}` | maintainer-written pin; the lock file lists third-party package names, versions, integrity hashes and one author e-mail (`i@izs.me`, from an npm package's metadata) | the files are the maintainer's; metadata is not copyrightable content | yes | **no** | none |
| `reference/node_modules/` | npm install of Fomantic-UI 2.9.4 + less 4.9.1 and dependencies | various | **not committed** (`.gitignore`), and never was in any ref | no | none |
| design values in `fomantic_qt/*.py` (`TOKENS`, `SETTINGS`, `TRANSITIONS`, ported module logic) | derived from Fomantic-UI LESS variables, CSS and module JS | MIT (Fomantic-UI) | yes | yes (they are the code) | ✓ — the Fomantic section is per module and complete as far as checked |
| `fomantic_qt/icon.py` `ADVANCE_EM` | advance widths measured from Fomantic's `icons` font (Font Awesome Free) in the reference browser | numbers only, no font data | yes | yes | ✓ (stated) |

### Maintainer-authored, no third-party content

- `fomantic_qt/` Python sources (apart from the derived values above), `harness/`, `tests/`,
  `scenarios/` (104 YAML files), `tools/vendor_noto.py`, `docs/`, `coverage.yaml`,
  `deviations.yaml`. All Python files carry `Copyright 2026 Iblis Lin` and
  `SPDX-License-Identifier: Apache-2.0`.
- Gallery markup in `harness/components/*.py` is either extracted at run time from the
  MIT-licensed `examples/components/*.html` of the npm package or written by the maintainer
  (docs/harness.md § Gallery markup policy); the unlicensed Fomantic documentation repository is never
  copied. Pictures the harness shows are generated by harness code.
- `report/` and `reference/gallery/` are generated and ignored; no ref has ever contained
  them. Report screenshots would carry the same Font Awesome caveat as item 1 if ever
  committed — keep them out of git.

### Neither present nor bundled (checked)

- Twemoji (CC BY 4.0), which Fomantic's emoji / flag CSS names by CDN URL: never bundled,
  fetched or drawn (`NOTICE`, emoji / flag paragraph).
- Font Awesome font files: not committed; only measured numbers (above).

## Repository LICENSE and NOTICE

- `LICENSE` is the unmodified Apache License 2.0 text. Correct.
- `NOTICE` names the project, its copyright, and every third-party component in the table
  above, with the full MIT text for Fomantic-UI (whose own `LICENSE.md` has no copyright line,
  so none can be reproduced) and pointers to the shipped OFL / MIT texts for Lato, Phosphor
  and Noto. Complete for `main`.
- After the packaging change moves `fonts/` and `images/` into the package, the NOTICE paths
  must follow (done in the packaging commit).
- Recommendation R1: the wheel must carry `LICENSE` and `NOTICE` (PEP 639 `license-files`)
  and the third-party licence texts next to their assets inside the package
  (`LICENSE_Lato.txt`, `icons/phosphor/LICENSE`, `noto/**/OFL.txt` / `LICENSE_*`), because
  the MIT and OFL conditions apply to each copy distributed.
- Recommendation R2 (from the consumer's adoption plan, Open Question 7): Noto emoji / flag
  assets are 11 files a consumer may not want; a later release could move them to an optional
  package. Not a licence problem; not done here.
- Recommendation R3: "Fomantic" is the upstream project's name. MIT grants no trademark
  rights; keep the word "unofficial" in the README and the PyPI summary. No Fomantic
  trademark policy was found; this is a courtesy, not a finding.

## Privacy scan

Sweep, with its control (the same flags found the control in 124 files, so the sweep ran):

```
rg -n -i --no-ignore --hidden -g '!.git' -g '!.env*' \
  '<the maintainer's internal names>' <worktree>
```

Hits at `main`:

- `docs/spike-report.md:46` — local absolute path (item 3).
- `fomantic_qt/icons/phosphor/thin/credit-card-thin.svg` — SVG path data `V100`; false
  positive.

The same patterns over every text diff of every ref (`git log --all -p`) found only those two
strings, so no private name was ever committed and later removed. An e-mail sweep of `main`
found only the maintainer's public address in copyright headers, the Lato designer's address
in the OFL notice, test fixtures (`example.com`, `a@b.co`) and one npm author address in
`package-lock.json`. No IP address, host name, token or password-like value was found
(`password|secret|tailscale|ngrok|10.x|192.168.x`: only test fixtures and the CSS class
`internal`).

Commit metadata: one author / committer identity on all 144 commits (the maintainer's name
with a personal webmail address, which differs from the `apache.org` address in the file
headers); `Co-Authored-By` trailers name Claude models with `noreply@anthropic.com`;
`Claude-Session` trailers (item 6). Nothing that needs rewriting.
