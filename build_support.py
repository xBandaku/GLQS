import functools
import hashlib
import os
import re
from pathlib import Path

import qsp_variables

SRC_DIR = Path(__file__).parent / "src"
BUILD_DIR = Path(__file__).parent / "build"
OUTPUT_QSPS = BUILD_DIR / "GLQS.qsps"
OUTPUT_QSP = BUILD_DIR / "GLQS.qsp"

# Girl Life 0.9.9.6, the only version this source supports. The workflow and the
# setup docs name the same commit; a test keeps them in step.
REFERENCE_COMMIT = "e979c25c5568b55879b3cbfe74bc769c913c9605"
REFERENCE_ROOT = Path(__file__).parent / "reference" / "nightly"
# CI sets this so that a missing reference or engine fails the run. Without it
# those checks are skipped, because a local build works without either.
REQUIRE_REFERENCE = bool(os.environ.get("GLQS_REQUIRE_REFERENCE"))

STANDALONE_FILES = [
    "01_setup.qsps",
    "02_readme.qsps",
    "03_hook.qsps",
]

# Each feature lists its _data fragment (when it has a table) right before the
# fragment that renders it.
SHARED_FILES = [
    "04_main_menu.qsps",
    "04_quick_tools.qsps",
    "05_clothing_data.qsps",
    "05_clothing.qsps",
    "05_clothing_store.qsps",
    "05_clothing_filter_data.qsps",
    "05_clothing_picker.qsps",
    "05_clothing_grant.qsps",
    "06_consumables_data.qsps",
    "06_consumables_menu.qsps",
    "07_stats_data.qsps",
    "07_stats_menu.qsps",
    "08_recurrent_data.qsps",
    "08_recurrent.qsps",
    "09_grades_data.qsps",
    "09_grades.qsps",
    "10_money.qsps",
    "11_relationships_data.qsps",
    "11_relationships.qsps",
    "12_bodymod.qsps",
    "13_health.qsps",
    "14_fame_data.qsps",
    "14_fame.qsps",
    "15_housing.qsps",
    "16_magic.qsps",
    "17_jobs_data.qsps",
    "17_jobs.qsps",
    "18_lifestyle.qsps",
    "19_presets.qsps",
]

SHARED_LOCATION_NAME = "mod_GLQS_main"

# Fragments the build reads directly, beyond assembling them.
CLOTHING_CATALOG_FILE = "05_clothing_data.qsps"
CLOTHING_MENU_FILE = "05_clothing.qsps"
CONSUMABLES_DATA_FILE = "06_consumables_data.qsps"
JOBS_DATA_FILE = "17_jobs_data.qsps"
NAMED_FILES = [CLOTHING_CATALOG_FILE, CLOTHING_MENU_FILE, CONSUMABLES_DATA_FILE, JOBS_DATA_FILE]

NAVIGATION_BEGIN = "!! GLQS_NAV_ACTIONS_BEGIN"
NAVIGATION_END = "!! GLQS_NAV_ACTIONS_END"
CLOTHING_ACTIONS_BEGIN = "!! GLQS_CLOTHING_ACTIONS_BEGIN"
CLOTHING_ACTIONS_END = "!! GLQS_CLOTHING_ACTIONS_END"
CLOTHING_LABELS_BEGIN = "!! GLQS_CLOTHING_LABELS_BEGIN"
CLOTHING_LABELS_END = "!! GLQS_CLOTHING_LABELS_END"
PROFILE_SCHEMA_BEGIN = "!! GLQS_PROFILE_SCHEMA_BEGIN"
PROFILE_SCHEMA_END = "!! GLQS_PROFILE_SCHEMA_END"

# Every data table is a list of pipe-delimited rows appended with $name[] = '...'.
NAV_ROW = re.compile(r"\$glqs_nb\[\]\s*=\s*'([^|']+)\|([^']+)'")
CLOTHING_ROW = re.compile(r"\$glqs_cc\[\]\s*=\s*'([^|']+)\|([^|']+)\|([^|']+)\|([^']+)'")
CONSUMABLE_ROW = re.compile(r"\$glqs_con\[\]\s*=\s*'([^|']*)\|([^|']*)\|([^|']*)\|([^']*)'")
JOB_ROW = re.compile(r"\$glqs_jb\[\]\s*=\s*'([^|']+)\|")
RECURRENT_ROW = re.compile(r"\$glqs_rc\[\]\s*=\s*'([^']*)'")
STATS_ROW = re.compile(r"\$glqs_st\[\]\s*=\s*'([^']*)'")
GRADE_ROW = re.compile(r"\$glqs_grade\[\]\s*=\s*'([^|']+)\|")
ARREST_ROW = re.compile(r"\$glqs_ar\[\]\s*=\s*'([^']*)'")
PICKER_FILTER_ROW = re.compile(r"\$glqs_pfd\[\]\s*=\s*'((?:[^']|'')*)'")
OLD_PRESET_KEY_ROW = re.compile(r"\$glqs_old_key\['S_\w+'\]\s*=\s*'S_([^']*)'")


@functools.lru_cache(maxsize=None)
def reference_files(root):
    """Location file by name. The game keeps them in subfolders of locations/
    and names are unique across those, so callers never need the folder."""
    return {path.stem: path for path in (root / "locations").rglob("*.qsrc")}


def reference_source(name):
    """The text of one base-game location, or None without a reference."""
    path = reference_files(REFERENCE_ROOT).get(name)
    return path.read_text(encoding="utf-8-sig") if path else None


@functools.lru_cache(maxsize=None)
def reference_variables(root):
    return qsp_variables.load_game(root)


def line_number(text, offset):
    return text.count("\n", 0, offset) + 1


def replace_marker_block(text, begin, end, body, end_indent):
    """Replace whatever sits between a BEGIN/END marker pair with body."""
    if text.count(begin) != 1 or text.count(end) != 1:
        raise ValueError(f"Expected exactly one {begin} / {end} marker pair")
    pattern = re.escape(begin) + r".*?" + re.escape(end)
    return re.sub(
        pattern,
        lambda _: f"{begin}\n{body}\n{end_indent}{end}",
        text,
        count=1,
        flags=re.DOTALL,
    )


def collect_fragments():
    all_files = sorted(SRC_DIR.glob("*.qsps"))
    missing = [name for name in STANDALONE_FILES if not (SRC_DIR / name).is_file()]
    if missing:
        raise ValueError("Standalone files are missing from src/: " + ", ".join(missing))
    standalone = [f for f in all_files if f.name in STANDALONE_FILES]
    standalone.sort(key=lambda f: STANDALONE_FILES.index(f.name))
    present = {f.name for f in all_files}
    missing_shared = [name for name in SHARED_FILES if name not in present]
    unexpected = sorted(present - set(STANDALONE_FILES) - set(SHARED_FILES))
    unlisted_named = [name for name in NAMED_FILES if name not in SHARED_FILES]
    if missing_shared or unexpected or unlisted_named:
        problems = []
        if missing_shared:
            problems.append("missing shared files: " + ", ".join(missing_shared))
        if unexpected:
            problems.append("unlisted source files: " + ", ".join(unexpected))
        if unlisted_named:
            problems.append("files the build reads are not in SHARED_FILES: " + ", ".join(unlisted_named))
        raise ValueError("Fragment manifest failed: " + "; ".join(problems))
    shared = [SRC_DIR / name for name in SHARED_FILES]
    return standalone, shared


def validate_fragment_contract(standalone_files, shared_files):
    """Reject wrapper mistakes before they can corrupt the assembled location."""
    problems = []
    for path in standalone_files:
        text = path.read_text(encoding="utf-8")
        if not re.search(r"(?m)^#\s+\S+", text):
            problems.append(f"{path.name} is standalone but has no location header")
        if not re.search(r"(?m)^---\s+\S+", text):
            problems.append(f"{path.name} is standalone but has no location footer")
    for path in shared_files:
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if re.match(r"^(#|---)\s", line):
                problems.append(f"{path.name}:{lineno} is shared but contains a location wrapper")
    if problems:
        raise ValueError("Fragment contract failed:\n  - " + "\n  - ".join(problems))


def extract_route_definitions(text):
    return set(re.findall(r"\$ARGS\[0\]\s*=\s*'([^']+)'", text))


def validate_route_definitions(text):
    """Reject duplicate simple handlers while allowing shared setup guards."""
    simple_routes = re.findall(r"(?m)^if \$ARGS\[0\]\s*=\s*'([^']+)':\s*$", text)
    duplicates = sorted(route for route in set(simple_routes) if simple_routes.count(route) > 1)
    if duplicates:
        raise ValueError("Duplicate simple route definitions: " + ", ".join(duplicates))


def extract_route_calls(text):
    return set(re.findall(
        r"(?:\b(?:gt|gs)\s+|\$?func\(\s*)'{1,2}mod_GLQS_main'{1,2}\s*,\s*'{1,2}([^']+)'{1,2}",
        text,
    ))


def validate_route_coverage(text):
    """Catch renamed/missing shared routes, including routes embedded in HTML."""
    definitions = extract_route_definitions(text)
    calls = extract_route_calls(text)
    missing = sorted(calls - definitions)
    if missing:
        raise ValueError("Routes are called but not defined in mod_GLQS_main: " + ", ".join(missing))
    unreferenced = sorted(definitions - calls)
    if unreferenced:
        print("Route coverage note: no static mod_GLQS_main call for " + ", ".join(unreferenced))


def extract_navigation_entries(text):
    return NAV_ROW.findall(text)


def validate_navigation_registry(text, route_definitions=None):
    """The action buttons are generated from the registry, so they can only
    differ from it if someone hand-edits an action outside the markers; this
    catches that, and registry keys that name no route."""
    registry_pairs = extract_navigation_entries(text)
    action_entries = re.findall(
        r"if \$glqs_current <> '([^']+)':\s*act '([^']+)': gt 'mod_GLQS_main', '([^']+)'",
        text,
    )
    action_pairs = [(key, label) for key, label, route in action_entries if key != "start" if key == route]
    if registry_pairs != action_pairs:
        raise ValueError("Navigation registry and action-button entries differ. Update the shared registry and renderer together.")
    if route_definitions is not None:
        missing = sorted({key for key, _ in registry_pairs} - route_definitions)
        if missing:
            raise ValueError("Navigation entries have no route definitions: " + ", ".join(missing))


def validate_navigation_template(text):
    """Ensure the source marker is present exactly once before expansion."""
    if text.count(NAVIGATION_BEGIN) != 1 or text.count(NAVIGATION_END) != 1:
        raise ValueError("The navigation fragment must contain exactly one navigation marker pair")
    if not extract_navigation_entries(text):
        raise ValueError("The navigation fragment contains no navigation entries")


def extract_recurrent_menu(text):
    """The recurrent menu body, delimited by the bulk handler that follows it."""
    match = re.search(
        r"if \$ARGS\[0\] = 'recurrent':(.*?)if \$ARGS\[0\] = 'recurrent_set':",
        text,
        flags=re.DOTALL,
    )
    if not match:
        raise ValueError("Recurrent menu route is missing")
    return match.group(1)


def validate_recurrent_toggle_contract(text):
    """Keep individually rendered cheat variables paired with their states."""
    individual = extract_recurrent_menu(text).split("$glqs_tbl2 =", 1)
    if len(individual) != 2:
        raise ValueError("Recurrent individual-toggle table is missing")
    table = individual[1]
    # Keys sit inside a QSP string literal, so both quotes are doubled. The
    # patterns used to close on a single quote and so never matched at all.
    direct_keys = set(re.findall(r"cheatVars\[''([^']+)''\]\s*=\s*iif", table))
    displayed_keys = set(re.findall(r"iif\(cheatVars\[''([^']+)''\]", table))
    if not direct_keys:
        raise ValueError("Recurrent individual-toggle table has no direct toggles")
    if direct_keys - displayed_keys:
        raise ValueError("Recurrent individual toggles missing displayed state: " + ", ".join(sorted(direct_keys - displayed_keys)))


def validate_recurrent_data(text, reference_cheatmenu=None):
    """The recurrent_data table drives both the toggle table and Enable/Disable
    All, so coverage between them holds by construction; this checks the rows
    themselves. A special row names a cheatmenu_din handler, which is checked
    against the nightly reference when it is available."""
    rows = RECURRENT_ROW.findall(text)
    if not rows:
        raise ValueError("Recurrent data table is empty")
    problems = []
    keys = []
    handlers = (
        set(re.findall(r"if \$ARGS\[0\]\s*=\s*'([^']+)':", reference_cheatmenu))
        if reference_cheatmenu is not None
        else None
    )
    for row in rows:
        parts = row.split("|")
        if len(parts) != 4 or not all(parts):
            problems.append(f"malformed row '{row}'")
            continue
        role, key, arg, _ = parts
        keys.append(key)
        if role == "bulk":
            if not arg.isdigit() or int(arg) == 0:
                problems.append(f"{key}: bulk on-value must be a positive number, got '{arg}'")
        elif role == "special":
            if handlers is not None and arg not in handlers:
                problems.append(f"{key}: cheatmenu_din has no '{arg}' handler")
        else:
            problems.append(f"{key}: unknown role '{role}'")
    duplicates = sorted({key for key in keys if keys.count(key) > 1})
    if duplicates:
        problems.append("duplicate keys " + ", ".join(duplicates))
    if problems:
        raise ValueError("Recurrent data table: " + "; ".join(problems))


def expand_navigation_actions(text):
    """Generate literal QSP actions from the single navigation registry."""
    validate_navigation_template(text)
    generated = "\n".join(
        f"\t\tif $glqs_current <> '{key}': act '{label}': gt 'mod_GLQS_main', '{key}'"
        for key, label in extract_navigation_entries(text)
    )
    return replace_marker_block(text, NAVIGATION_BEGIN, NAVIGATION_END, generated, "\t\t")


def expand_clothing_store(text, catalog_text, menu_text):
    """Fill the store_detail label and picker-action blocks from the catalog
    rows and the store buttons in the clothing menu."""
    rows = CLOTHING_ROW.findall(catalog_text)
    if not rows:
        raise ValueError("Clothing catalog contains no labeled rows")
    label_rows = re.findall(r"act '([^']+)': gt 'mod_GLQS_main', 'store_detail', '([^']+)'", menu_text)
    labels = {store: label for label, store in label_rows}
    stores_with_rows = {store for store, _, _, _ in rows}
    missing_labels = sorted(stores_with_rows - labels.keys())
    if missing_labels:
        raise ValueError("Clothing stores missing menu labels: " + ", ".join(missing_labels))

    generated_labels = "\n".join(
        f"\tif $glqs_store = '{store}': $glqs_label = '{label}'"
        for store, label in labels.items()
        if store in stores_with_rows
    )
    generated_actions = []
    for store in labels:
        store_rows = [row for row in rows if row[0] == store]
        if not store_rows:
            continue
        generated_actions.append(f"\tif $glqs_store = '{store}':")
        generated_actions.extend(
            f"\t\tact '{label}': gt 'mod_GLQS_main', 'item_picker', '{kind}', '{key}', '{store}', '{label}'"
            for _, kind, key, label in store_rows
        )
        generated_actions.append("\tend")

    text = replace_marker_block(text, CLOTHING_LABELS_BEGIN, CLOTHING_LABELS_END, generated_labels, "\t")
    return replace_marker_block(text, CLOTHING_ACTIONS_BEGIN, CLOTHING_ACTIONS_END, "\n".join(generated_actions), "\t")


def profile_schema_signature():
    stats = (SRC_DIR / "07_stats_data.qsps").read_text(encoding="utf-8")
    layout = [tuple(row.split("|")[1:3]) for row in STATS_ROW.findall(stats)]
    consumables = (SRC_DIR / CONSUMABLES_DATA_FILE).read_text(encoding="utf-8")
    layout.extend((kind, key) for kind, _, _, key in extract_consumable_metadata(consumables))
    recurrent = (SRC_DIR / "08_recurrent_data.qsps").read_text(encoding="utf-8")
    layout.extend(tuple(row.split("|")[:3]) for row in RECURRENT_ROW.findall(recurrent))
    presets = (SRC_DIR / "19_presets.qsps").read_text(encoding="utf-8")
    layout.extend(re.findall(r"'profile_add', ('[STR]_[^']+'.*)", presets))
    return hashlib.sha256(repr(layout).encode("utf-8")).hexdigest()[:16]


def assemble(standalone_files, shared_files):
    parts = []
    for f in standalone_files:
        parts.append(f.read_text(encoding="utf-8"))

    parts.append(f"# {SHARED_LOCATION_NAME}\n")
    for f in shared_files:
        text = f.read_text(encoding="utf-8")
        # Expansions are selected by their marker, not by filename.
        # Gating the clothing one on its filename meant renaming that file
        # (and dutifully updating SHARED_FILES) silently skipped it: the
        # markers survived as inert comments, the item picker assembled with 0
        # of its 82 actions, and every validator and lint still passed.
        # lint_unexpanded_markers now catches that too.
        if NAVIGATION_BEGIN in text:
            text = expand_navigation_actions(text)
        if CLOTHING_ACTIONS_BEGIN in text:
            catalog = (SRC_DIR / CLOTHING_CATALOG_FILE).read_text(encoding="utf-8")
            menu = (SRC_DIR / CLOTHING_MENU_FILE).read_text(encoding="utf-8")
            text = expand_clothing_store(text, catalog, menu)
        if PROFILE_SCHEMA_BEGIN in text:
            text = replace_marker_block(
                text, PROFILE_SCHEMA_BEGIN, PROFILE_SCHEMA_END,
                f"\t$glqs_profile_signature = '{profile_schema_signature()}'", "\t",
            )
        parts.append(text)
    parts.append(f"--- {SHARED_LOCATION_NAME} ---------------------------------\n")
    return "\n".join(p.rstrip("\n") + "\n" for p in parts)


def validate_assembled(text):
    """Every whole-build validator. build.py, the tests and the edit hook all
    call this, so none of them can quietly skip a check the others run."""
    validate_route_definitions(text)
    validate_route_coverage(text)
    validate_navigation_registry(text, extract_route_definitions(text))
    validate_recurrent_toggle_contract(text)
    has_reference = bool(reference_files(REFERENCE_ROOT))
    if REQUIRE_REFERENCE and not has_reference:
        raise ValueError(f"No game source in {REFERENCE_ROOT}")
    validate_recurrent_data(text, reference_source("cheatmenu_din"))
    validate_consumable_metadata(
        (SRC_DIR / CONSUMABLES_DATA_FILE).read_text(encoding="utf-8")
    )
    validate_job_ids(
        (SRC_DIR / JOBS_DATA_FILE).read_text(encoding="utf-8"), reference_source("jobs_list")
    )
    if has_reference:
        validate_game_variables(text, reference_variables(REFERENCE_ROOT))
    else:
        print("Game variable check skipped: reference/nightly is absent")


# Variables GLQS reads or writes that are not the game's and do not carry the
# glqs_ prefix. Each entry has to stay unknown to the game and in use here, so
# the list cannot hide a rename or outlive its reason.
OWN_KEYS = {
    # The room-link switch, stored beside the game's cheat switches.
    ("cheatvars", "cheatsp"),
    ("cheatvars", "cheatsp_defaulted"),
}
OWN_NAMES = {
    # Written by older GLQS versions, still read when such a save is loaded.
    "shopreturn",
    "shoparg",
}
# The game reads mod_info but leaves assigning it to each mod.
MOD_INTERFACE = {"mod_info"}

# Data tables whose rows hold a game variable key: row pattern, the field with
# the key, and the variable the menus build from it.
KEYED_TABLES = [
    (CONSUMABLE_ROW, 3, "mc_inventory['{}']"),
    (GRADE_ROW, 0, "class['school_{}_grade']"),
    (RECURRENT_ROW, 1, "cheatVars['{}']"),
    (ARREST_ROW, 0, "policeQW['{}']"),
]


def validate_game_variables(text, game):
    """Every variable GLQS uses must be one the game assigns, or one of ours.

    QSP reads an unknown variable as 0 or an empty string and never reports
    it, so without this a rename in the game turns a cheat into a silent no-op.
    A key put together at run time is only checked by its array name, except for
    keys that come from the data tables, which are checked row by row."""
    code = re.sub(r"(?m)^(#|---).*$", "", text)
    problems = []
    used = qsp_variables.uses(code)
    # Table cells that the picker and the stats screens evaluate as code.
    for match in PICKER_FILTER_ROW.finditer(code):
        used += qsp_variables.uses(match[1].split("|")[3].replace("''", "'"), line_number(code, match.start()))
    stat_keys = set()
    for match in STATS_ROW.finditer(code):
        kind, key = match[1].split("|")[1:3]
        stat_keys.add(key)
        used += qsp_variables.uses(
            f"skill_lvl['{key}']" if kind == "lvl" else key, line_number(code, match.start())
        )
    for pattern, field, variable in KEYED_TABLES:
        for match in pattern.finditer(code):
            cells = match.groups() if pattern.groups > 1 else match[1].split("|")
            used += qsp_variables.uses(variable.format(cells[field]), line_number(code, match.start()))

    assigned = {use.name for use in used if use.written}
    for use in sorted(set(used), key=lambda use: (use.line, use.name, use.key or "")):
        shown = use.name.replace(qsp_variables.HOLE, "<...>")
        if use.name.startswith("glqs_"):
            if use.name in game.used:
                problems.append(f"line {use.line}: the game also uses {shown}")
            elif use.name not in assigned:
                problems.append(f"line {use.line}: {shown} is never assigned")
        elif use.name in OWN_NAMES or (use.name, use.key) in OWN_KEYS:
            continue
        elif use.name not in game.written and use.name not in MOD_INTERFACE:
            problems.append(f"line {use.line}: the game has no variable {shown}")
        elif use.plain and use.name in game.keyed and use.name not in (
            game.plain_read if use.written else game.plain_written
        ):
            problems.append(f"line {use.line}: the game only uses {shown} with a key")
        elif use.key is not None and (use.name, use.key) not in game.keys:
            if not (use.name == "mc_inventory" and use.key in game.shelf_keys):
                problems.append(f"line {use.line}: the game has no {shown}['{use.key}']")

    for name in sorted(OWN_NAMES & game.used):
        problems.append(f"OWN_NAMES lists {name}, which the game uses")
    for name, key in sorted(OWN_KEYS & game.keys):
        problems.append(f"OWN_KEYS lists {name}['{key}'], which the game uses")
    for name in sorted(OWN_NAMES - {use.name for use in used}):
        problems.append(f"OWN_NAMES lists {name}, which GLQS no longer uses")
    for name, key in sorted(OWN_KEYS - {(use.name, use.key) for use in used}):
        problems.append(f"OWN_KEYS lists {name}['{key}'], which GLQS no longer uses")
    for match in OLD_PRESET_KEY_ROW.finditer(code):
        if match[1] not in stat_keys:
            problems.append(f"line {line_number(code, match.start())}: preset key S_{match[1]} is not in the stats table")
    if problems:
        raise ValueError(
            f"Variables that do not match the game source in {REFERENCE_ROOT}"
            f" (expected commit {REFERENCE_COMMIT[:8]}):\n  - " + "\n  - ".join(problems)
        )


def extract_consumable_metadata(text):
    return CONSUMABLE_ROW.findall(text)


def validate_consumable_metadata(text):
    rows = extract_consumable_metadata(text)
    if not rows:
        raise ValueError("Consumable metadata table is empty")
    kinds = {"stack", "single"}
    invalid = sorted({kind for kind, _, _, _ in rows} - kinds)
    if invalid:
        raise ValueError("Consumable metadata has unknown roles: " + ", ".join(invalid))
    incomplete = [
        f"row {index + 1}"
        for index, (_, category, label, key) in enumerate(rows)
        if not category or not label or not key
    ]
    if incomplete:
        raise ValueError("Consumable metadata has incomplete rows: " + ", ".join(incomplete))
    # One row per item: the menu and Set All both walk this table, so a key
    # listed twice would be shown twice or granted with conflicting kinds.
    keys = [key for _, _, _, key in rows]
    duplicates = sorted({key for key in keys if keys.count(key) > 1})
    if duplicates:
        raise ValueError("Consumable metadata has duplicate keys: " + ", ".join(duplicates))


def extract_job_ids(text):
    return JOB_ROW.findall(text)


def extract_reference_job_ids(text):
    return re.findall(r"if \$ARGS\[0\]\s*=\s*'([^']+)':", text)


def validate_job_ids(text, reference_text=None):
    """Keep the mod's job manifest aligned with the base game when available.
    We validate against the nightly reference if present, and otherwise do a
    repository-local sanity check so the script still catches malformed or
    duplicated IDs without depending on an external checkout."""
    job_ids = extract_job_ids(text)
    if not job_ids:
        raise ValueError("Job ID table is empty")

    duplicates = sorted({job_id for job_id in job_ids if job_ids.count(job_id) > 1})
    if duplicates:
        raise ValueError("Duplicate job IDs: " + ", ".join(duplicates))

    malformed = sorted(job_id for job_id in job_ids if not re.fullmatch(r"[A-Za-z0-9_]+", job_id))
    if malformed:
        raise ValueError("Malformed job IDs: " + ", ".join(malformed))

    if reference_text is not None:
        reference_ids = extract_reference_job_ids(reference_text)
        missing = sorted(set(reference_ids) - set(job_ids))
        extra = sorted(set(job_ids) - set(reference_ids))
        if missing or extra:
            error = "Job ID mismatch against canonical reference:"
            if missing:
                error += " missing=" + ", ".join(missing)
            if extra:
                error += "; extra=" + ", ".join(extra)
            raise ValueError(error)

    return sorted(set(job_ids))


def lint_apostrophes_in_comments(text):
    """QSP comments starting with !! do NOT reliably suppress quote-parsing.
    A raw apostrophe (e.g. in "game's") inside a !! comment can open an
    unterminated string that corrupts all block-nesting after it, producing
    a misleading '[end] not found' error somewhere else entirely.
    Doubled '' (the QSP escape) is fine and ignored here."""
    problems = []
    for i, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("!!"):
            cleaned = stripped.replace("''", "")
            if "'" in cleaned:
                problems.append((i, line))
    return problems


def lint_non_ascii(text):
    """QSP's parser only handles ASCII. Smart quotes, em-dashes, etc.
    anywhere -- including inside comments -- throw a syntax error."""
    problems = []
    for i, line in enumerate(text.splitlines(), start=1):
        for ch in line:
            if not (ch == "\t" or 0x20 <= ord(ch) <= 0x7E):
                problems.append((i, line))
                break
    return problems


def lint_unbalanced_template_markers(text):
    """<< >> template markers must open and close inside the same string
    literal -- they cannot span a '+' concatenation. Both compile fine
    with qsp-cli (which never executes the code) and only fail in-game with
    a 'Bracket not found' error. This scans every literal in the whole file,
    not line-by-line -- a literal that itself spans multiple physical lines
    has no complete match on either of its lines individually, so a per-line
    scan silently misses it. Flags any literal where << and >> counts don't
    match, reporting the line the literal starts on. Both quote types have to
    be read together: an apostrophe inside a double-quoted literal, as in
    html_escape, would otherwise turn every later literal inside out."""
    lines = text.splitlines()
    return [
        (lineno, lines[lineno - 1])
        for literal, lineno in qsp_variables.string_literals(text)
        if literal.count("<<") != literal.count(">>")
    ]


def lint_empty_template_markers(text):
    """'<< >>' (nothing but whitespace between the markers) is always invalid
    QSP -- typically typed as literal text describing the << >> syntax
    itself (e.g. in a changelog string) rather than intended as real
    interpolation. Compiles fine with qsp-cli, fails in-game with a plain
    'Syntax error'. Matched against the whole file rather than line-by-line
    so a marker pair split across a multi-line literal is still caught."""
    lines = text.splitlines()
    problems = []
    for m in re.finditer(r"<<\s*>>", text):
        lineno = line_number(text, m.start())
        problems.append((lineno, lines[lineno - 1]))
    return problems


def lint_unexpanded_markers(text):
    """Every GLQS_*_BEGIN/END pair in the assembled output is a placeholder a
    build-time expansion is meant to fill. If the expansion never runs, the
    markers survive as inert QSP comments with nothing between them, and
    nothing else notices -- every other validator and lint passes and the
    build prints SUCCESS. That is how an item picker with 0 of its 82 actions
    could be produced by renaming one source file. An empty body is a build
    failure, not a warning."""
    problems = []
    pattern = re.compile(
        r"^[ \t]*!! (GLQS_\w+)_BEGIN[ \t]*\r?$(.*?)^[ \t]*!! \1_END",
        re.DOTALL | re.MULTILINE,
    )
    for match in pattern.finditer(text):
        if not match.group(2).strip():
            problems.append((line_number(text, match.start()), match.group(1)))
    return problems


def lint_numeric_arg_from_string_slot(text):
    """QSP keeps each argument's numeric and string value in separate slots, and
    the base game has to choose between them explicitly -- see the
    iif(modARGS[0]=0, $modARGS[0], modARGS[0]) dispatch in mod_system.qsrc.
    Assigning a plain (numeric) variable from $ARGS[n] therefore reads the
    string slot, which is empty whenever the caller passed a number, so the
    variable silently becomes 0 instead of erroring. This shipped twice: once as
    glqs_ip_idx = $ARGS[3] in item_grant, and again in v0.36.1 when the clothing
    refactor reintroduced it at both item_pick and item_grant while this lint
    was not yet on this branch. Every clothing grant wrote to array index 0, no
    item was ever added, and nothing reported a problem.
    Use ARGS[n] for a number, or val($ARGS[n]) if the caller genuinely sends a
    numeric string."""
    problems = []
    # QSP names are case-insensitive, and local declares a variable the same way.
    assignment = re.compile(
        r"^\s*(?:local\s+)?[a-z_][a-z0-9_]*\s*=\s*\$ARGS\[\d+\]", re.IGNORECASE
    )
    for i, line in enumerate(text.splitlines(), start=1):
        if assignment.match(line):
            problems.append((i, line))
    return problems


def lint_version_mismatch(text):
    """$mod_info[1] (01_setup.qsps, shown on the game's mod-selection screen) and
    the top changelog entry (02_readme.qsps, shown on the in-game readme screen)
    encode the same version independently and must be bumped together. Nothing
    else catches drift between them -- it compiles fine and only shows up as the
    wrong version displayed in one of the two places in-game. Returns None if
    they agree, else (mod_info_version, changelog_version) as 'X.Y.Z' strings.
    A version that cannot be found is reported as 'not found' rather than
    passing, so a format change cannot switch this lint off unnoticed."""
    mod_info_match = re.search(r"\$mod_info\[1\]\s*=\s*'(\d)(\d{2})(\d{2})'", text)
    changelog_match = re.search(
        r"'<b>Version (\d+)\.(\d+)(?:\.(\d+))?\s*(?:-\s*Current)?</b>'", text
    )

    mod_info_version = "not found"
    if mod_info_match:
        mi_major, mi_minor, mi_patch = mod_info_match.groups()
        mod_info_version = f"{int(mi_major)}.{int(mi_minor)}.{int(mi_patch)}"

    changelog_version = "not found"
    if changelog_match:
        cl_major, cl_minor, cl_patch = changelog_match.groups()
        changelog_version = f"{int(cl_major)}.{int(cl_minor)}.{int(cl_patch or 0)}"

    if not mod_info_match or not changelog_match or mod_info_version != changelog_version:
        return (mod_info_version, changelog_version)
    return None


def lint_block_balance(text):
    """Rough check that every multi-line 'if ...:' and 'act 'x':' block has
    a matching 'end'. Not a full parser -- doesn't understand elseif chains
    perfectly or single-line if/act -- but catches the common mistake of a
    missing/extra end before you waste time in-game hunting for it."""
    depth = 0
    stack = []
    unmatched_ends = []
    for i, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if re.match(r"^if\s.*:$", stripped) or re.match(r"^act\s+'[^']*':$", stripped):
            depth += 1
            stack.append((i, stripped[:60]))
        elif stripped == "end":
            if stack:
                stack.pop()
            else:
                unmatched_ends.append((i, "end without an open block"))
            depth -= 1
    return depth, unmatched_ends + stack


def _line_hits(lint):
    """Adapt a lint that returns (lineno, line) pairs to printable lines."""
    return lambda text: [f"line {lineno}: {line.strip()}" for lineno, line in lint(text)]


def _block_balance_hits(text):
    depth, stack = lint_block_balance(text)
    if depth == 0 and not stack:
        return []
    return [f"final depth {depth} (should be 0); unmatched blocks:"] + [
        f"line {lineno}: {snippet}" for lineno, snippet in stack
    ]


def _version_hits(text):
    mismatch = lint_version_mismatch(text)
    if not mismatch:
        return []
    mod_info_version, changelog_version = mismatch
    return [
        f"01_setup.qsps $mod_info[1] says {mod_info_version}",
        f"02_readme.qsps top changelog entry says {changelog_version}",
    ]


# (heading, explanation lines, check returning printable problem lines)
LINTS = [
    (
        "Raw apostrophes found inside !! comments:",
        ["these can corrupt QSP's parser -- remove the apostrophe or rephrase the comment"],
        _line_hits(lint_apostrophes_in_comments),
    ),
    (
        "Non-ASCII characters found (smart quotes, em-dashes, etc.):",
        [],
        _line_hits(lint_non_ascii),
    ),
    (
        "Unbalanced << >> template markers inside a string literal:",
        ["<< and >> must open/close in the same literal -- they can't span a '+' concatenation"],
        _line_hits(lint_unbalanced_template_markers),
    ),
    (
        "Empty << >> template markers found:",
        ["nothing between << and >> is always invalid QSP; to describe the syntax",
         "as plain text, rephrase it in words instead of typing the brackets"],
        _line_hits(lint_empty_template_markers),
    ),
    (
        "if/act/end block imbalance:",
        [],
        _block_balance_hits,
    ),
    (
        "Build-time marker block was never expanded:",
        ["the BEGIN/END pair is still empty, so the generated actions are",
         "missing -- check the expansion in assemble() still finds this marker"],
        lambda text: [f"line {lineno}: {name}_BEGIN/_END is empty" for lineno, name in lint_unexpanded_markers(text)],
    ),
    (
        "Numeric variable assigned from the string argument slot:",
        ["$ARGS[n] is empty when the caller passed a number, so the variable",
         "silently becomes 0 -- use ARGS[n], or val($ARGS[n]) if the caller",
         "really sends a numeric string"],
        _line_hits(lint_numeric_arg_from_string_slot),
    ),
    (
        "Version mismatch between mod_info and changelog:",
        ["bump both together -- $mod_info[1] drives the mod-selection screen, the",
         "changelog entry drives the in-game readme, and nothing else syncs them"],
        _version_hits,
    ),
]


def run_lints(text):
    ok = True
    for heading, explanation, check in LINTS:
        hits = check(text)
        if not hits:
            continue
        ok = False
        print(f"\n[LINT] {heading}")
        for line in explanation:
            print(f"       {line}")
        for hit in hits:
            print(f"    {hit}")
    return ok
