---
paths:
  - "README.md"
  - "CHANGELOG.md"
  - "docs/**"
  - "NOTICE"
---

# Writing style: simplified technical English (maintainer, 2026-12-20)

fomantic-qt is read by developers around the world. Many of them read English as a second language
or through machine translation. Write the README, `docs/`, the CHANGELOG, issues and release notes in
a simplified technical English based on ASD-STE100. Full STE100 compliance (its approved dictionary)
is not required. Code comments and docstrings are not covered by this rule.

## The five rules

1. **One statement or one instruction in each sentence.** A descriptive sentence has 25 words or
   fewer. A procedural sentence (a step) has 20 words or fewer.
2. **Use the active voice.** Write "The accordion emits `titleClicked`", not "`titleClicked` is
   emitted".
3. **Use one word for one thing.** Use the same term every time for the same concept (for example
   `item`, `title`, `content`, `summary`; do not change to "entry", "header" or "body"). Define a
   term the first time a document uses it.
4. **Write procedures as numbered steps.** Use one action in each step. Write the expected result
   after the steps, apart from them.
5. **Use simple verbs.** Do not use phrasal verbs ("set up", "get rid of") or -ing forms where a
   single verb is possible: write "configure", "remove", "to load" or "when it loads".

## Also

- Put the result or the decision first, then the details.
- Use a list or a table for parallel facts, not a long sentence with commas.
- Keep code, identifiers, file names and command output exactly as they are.
