# Working on GLQS

GLQS is a QSP cheat mod for Girl Life. Source is plain-text `src/*.qsps`
fragments that `build.py` assembles into one `mod_GLQS_main` location and
compiles to `build/GLQS.qsp`. Read [CLAUDE.md](CLAUDE.md) for the detailed
architecture, lint rules and history, and [the research index](research/qsp-technical-reference/README.md)
for QSP, Girl Life and GLQS findings. The shared research came from GLSS on
2026-10-14; its GLSS examples and old validation do not validate GLQS.

## Changes and checks

- Write plain prose. Do not use em dashes or emoji in docs, commits, PRs or
  logs. Change only the requested scope, match the surrounding code, and make
  comments explain why rather than restate the code.
- Edit `src/*.qsps` for gameplay changes. `build/GLQS.qsps` and
  `build/GLQS.qsp` are generated; never edit them.
- Run the full suite:

  ```powershell
  python -m unittest discover -s tests -v
  ```

  Runtime tests skip when Node, the optional engine packages or the pinned
  reference are absent. Set `GLQS_REQUIRE_REFERENCE=1`, as CI does, to make
  the tests and the build fail instead. They do not cover full-game saves.
- Compile with `python build.py` after making `@qsp/cli@1.0.5` available as
  `qsp-cli`. The local ignored installation can be used in PowerShell with:

  ```powershell
  $env:PATH = (Resolve-Path 'build/tooling/node_modules/.bin').Path + ';' + $env:PATH
  python build.py
  ```

- The build writes `build/GLQS.qsp`; it does not install it into the game.
  Compilation and static tests do not replace in-game checks. Record which
  checks ran and their limits; do not claim runtime validation from a compile.

## Source layout

- Almost everything lives in `mod_GLQS_main`; each screen is an
  `if $ARGS[0] = 'route':` block in a shared fragment. For a new top-level
  screen, add the route and register it in `$glqs_nb` in `04_main_menu.qsps`.
  Link nested screens from their parent without adding a nav entry.
- `STANDALONE_FILES` and `SHARED_FILES` in `build_support.py` are explicit
  ordered manifests; add new fragments there. Standalone files keep their own
  `# name` / `--- name ---` wrapper, while shared fragments must have none.
- Preserve every `GLQS_*_BEGIN` / `GLQS_*_END` generation marker. The build
  expands the navigation actions, clothing labels/actions and preset schema.
- Data tables are `$name[] = 'a|b|c'` rows read with
  `gs 'mod_GLQS_main', 'split_row', $row` into `$glqs_field[...]`. Copy the
  fields before the next call, and update the matching row pattern in
  `build_support.py` if a table's syntax changes.
- Whole-build validators and lints live in `build_support.py`; add new checks
  there, not in one caller.

## QSP traps

- ASCII only, including comments. Do not put raw apostrophes in `!!` comments;
  doubled `''` is fine.
- Never assign a numeric variable from `$ARGS[n]`; use `ARGS[n]`, or
  `val($ARGS[n])` if the caller sends a numeric string. The string slot is
  empty when the caller passed a number, so the variable silently becomes 0.
- `<< >>` template markers must open and close inside one string literal and
  must never be empty.
- `$ARGS` is local to each `gs`/`gt`, but `act` and `exec:` bodies run later at
  click time. Copy anything they need into a `glqs_` global first.
- Bump both `$mod_info[1]` in `01_setup.qsps` and the top changelog entry in
  `02_readme.qsps` on every version change.

## Upstream reference

Treat `reference/nightly/` as read-only. It is ignored and pinned to Girl
Life 0.9.9.6, the only version GLQS supports, at
`e979c25c5568b55879b3cbfe74bc769c913c9605`, not an automatic latest checkout
or a verified match for an installed game. Check it before using a base-game
variable, array key, handler or hook; never guess those names. Locations sit in
subfolders of `locations/`, so find a file by name, not by path. Its presence
enables the job ID, recurrent-handler and game variable checks against
upstream. The variable check fails the build for any variable the game does not
assign. Give GLQS's own variables the `glqs_` prefix. The short lists beside
`validate_game_variables` in `build_support.py` are for names that cannot have
it, not for silencing the check.

To move the pin, change `REFERENCE_COMMIT` and the commit in the workflow,
this file, `CLAUDE.md` and `REQUIREMENTS.md`; a test compares them. Do not use
v0.36.1 as a working reference: it is the release where every clothing grant
wrote to index 0.

Project-local `.claude/` automation is absent from this checkout; run the
build and tests explicitly. Pushing a `v*` tag runs
`.github/workflows/release.yml`, which reuses the build workflow and publishes
its tested `GLQS.qsp`.
