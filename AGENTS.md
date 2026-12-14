# AGENTS.md

Shorts are short, visual stories about using Datum Cloud, each with a dense companion reference. Read the reference first: it holds the measured facts, commands, manifests and caveats.

## Finding things

```
shorts/<topic>/short-<topic>.md              the story: figures, a few snippets, links into the reference
shorts/<topic>/short-<topic>-reference.md    the facts: numbered sections, recipes, errors table, transcripts, sources
shorts/<topic>/assets/                       figures, GIFs, and (newer topics) assets/lab/ with manifests, scripts and data
```

- `ls shorts/` lists the topics. Each reference opens with a tag legend and its sections are numbered, so link to a section (`#5-...`), not the file.
- Trust the tags. `[V]` was run in a live project on the date given, `[D]` comes from docs, `[C]` from CLI output, `[N]` is an old field note, `[?]` is open or untested. Check the version and date line: Compute is in preview and its APIs are `v1alpha`.
- `assets/lab/data/` holds the captured output behind each claim. `assets/lab/README.md` (where present) is the ordered rerun guide. Manifests contain `<placeholders>`; fill in your own, and read the comments in them before copying.

## Writing a Short

- Open with a task the reader recognizes. Show the baseline and the change side by side, then the observable difference.
- Keep the Short visual and light. Step-by-step tables, logs and long lists belong in the reference; link to its sections.
- Every Short has a reference, and each links to the other (front matter: `reference file:` / `short file:`). Use relative links for files in the branch and check that they resolve.
- Figures need alt text and should read at phone width. Keep editable sources next to the exports.
- Don't end a Short with a summary, caveat list or call to action.
- Say regions (`us-east-1`), not city names.

## Evidence

- Run it. Record the command, versions, date, location, timings with sample size, and the client-visible result. A deploy that succeeds does not show that a client can reach it.
- Mark each claim measured, documented, or untested, and say what was not run.
- Limit a claim to what was observed. One failing issuer is not "issuers behind a Datum ALB fail". If a failure depends on layout, name it (for example which site loss a quorum survives).
- Check claims against Datum's published docs. Do not contradict them without checking; if the lab disagrees, file the difference against the docs and word the note as an observation.
- Do not promise unreleased features. No "soon". Describe preview or planned work as a direction that was not tested, and link only published pages, not unmerged PRs.

## Safety and privacy

- No tokens, keys, cookies, passwords or real hostnames, account names or IDs in text, captures, scripts or images. Use placeholders and `example`/`.invalid` addresses. Scan the diff before pushing.
- Say who might copy a config. If a file readers will copy is weaker than what they should run (for example a rule on `sub` alone), put the warning in the file and point to the hardened one.
- Keep snippets, figures and manifests consistent: if a header, claim or rule is in one, it is in all three, or the text says why not.
- Name third-party products accurately, add a trademark and non-affiliation note under the hero for vendor products, and do not host or link vendor software.
- Tear the lab down, verify the inventory, retire any credentials used, and state what is still running in the PR.

## Pull requests

- Title: `shorts (<area>): <title>`, for example `shorts (compute): ...`; `chore: ...` for non-content changes.
- Description: one sentence on what it adds, then links to the Short, the reference, `assets/` and the lab README, pinned to the latest commit. Update the links when you push.
- Prefer one clean commit on top of `main`.
- Commits and PRs carry only the human author's attribution: no co-author trailers and no "generated with" lines.
- Reviews come from the code owners in `.github/CODEOWNERS`. Address each review point in the files, not only in a reply.
