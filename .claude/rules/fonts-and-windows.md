---
paths:
  - "fomantic_qt/assets/**"
  - "fomantic_qt/**/*font*.py"
  - "fomantic_qt/checkbox.py"
  - "fomantic_qt/emoji.py"
  - "fomantic_qt/flag.py"
  - "tools/vendor_*.py"
  - "tests/test_fonts.py"
  - "tests/windows_fonts.py"
  - ".github/workflows/fonts.yml"
---

# Font files, and what only Windows shows (maintainer, 2026-12-27)

Qt loads only TrueType, TrueType collections and OpenType with `QFontDatabase.addApplicationFont()`. Its
documentation says so. On Linux a WOFF file loads all the same. On Windows the result is -1.

This went wrong two times:

| Version | File | What occurred on Windows |
|---|---|---|
| 0.3.0 | Lato as WOFF2 | the font did not load. 0.3.1 has TrueType files |
| 0.25.0 | `Checkbox.woff` | the first check of a `Checkbox` ended the program of a user (#110). 0.25.1 has a TrueType file |

After the first time we changed one font and did not look for others. The test ran on Windows, but with the
`offscreen` platform. That platform has the font engine of Linux.

## Rules

1. **A font file in the package is TrueType or OpenType.** Fomantic-UI ships WOFF and WOFF2. Convert the file
   with a script in `tools/`, and compare the glyphs before and after. `tests/test_fonts.py` refuses other
   formats by the first bytes of the file, not by its name.
2. **When a file has a fault of its format, look at each file of that kind.** Do not correct only the file
   that failed.
3. **A resource that does not load raises nothing in a `paintEvent`.** An exception there can end the process
   on Windows. Write one line to the log for each file, and draw something else or nothing. This applies to
   fonts and to pictures.
4. **A green test on `windows-latest` with `offscreen` says nothing about fonts on Windows.** Use the platform
   `windows`, as `tests/windows_fonts.py` does. Paint the thing, and count its pixels.
5. **"The process did not end" is no proof.** The same fault ended the program on Windows 10, and on Windows
   Server only the box was not there. Look at the id of the font, at the pixels and at the log.
