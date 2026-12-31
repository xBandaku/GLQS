import io
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import build
import build_support


# One preset captured by GLQS 0.40.0 in Girl Life 0.9.9.2, as its slot and as its
# export parts. Skills and stacks all differ, so values that shift are visible.
OLD_PRESET = Path(__file__).parent / "fixtures" / "preset-0.40.0.json"


def skip_unless_required(reason):
    """Skip locally, but fail where GLQS_REQUIRE_REFERENCE says nothing may skip."""
    if build_support.REQUIRE_REFERENCE:
        raise AssertionError(reason)
    raise unittest.SkipTest(reason)


def assemble_real_tree():
    standalone, shared = build_support.collect_fragments()
    build_support.validate_fragment_contract(standalone, shared)
    return build_support.assemble(standalone, shared)


class BuildValidationTests(unittest.TestCase):
    def test_real_source_tree_passes_every_check(self):
        text = assemble_real_tree()
        with redirect_stdout(io.StringIO()) as out:
            build_support.validate_assembled(text)
            ok = build_support.run_lints(text)
        self.assertTrue(ok, out.getvalue())

        catalog = (build_support.SRC_DIR / build_support.CLOTHING_CATALOG_FILE).read_text(
            encoding="utf-8"
        )
        picker_actions = [
            line for line in text.splitlines()
            if line.lstrip().startswith("act ")
            and "gt 'mod_GLQS_main', 'item_picker'" in line
        ]
        catalog_rows = re.findall(
            r"\$glqs_cc\[\]\s*=\s*'[^']+'", catalog
        )
        self.assertEqual(len(picker_actions), len(catalog_rows))

    def test_non_ascii_source_is_written_and_reported(self):
        text = assemble_real_tree() + "!! smart \u2014 punctuation\n"
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "GLQS.qsps"
            with mock.patch.multiple(
                build_support,
                BUILD_DIR=Path(tmp),
                OUTPUT_QSPS=output,
                collect_fragments=mock.Mock(return_value=([], [])),
                validate_fragment_contract=mock.Mock(),
                assemble=mock.Mock(return_value=text),
            ), redirect_stdout(io.StringIO()) as out:
                with self.assertRaises(SystemExit) as exit_info:
                    build.main()
            self.assertEqual(exit_info.exception.code, 1)
            self.assertTrue(output.exists())
        self.assertIn("[LINT] Non-ASCII", out.getvalue())

    def test_route_calls_support_qsp_escaped_quotes(self):
        text = (
            "gs ''mod_GLQS_main'', ''item_grant''\n"
            "gt 'mod_GLQS_main', 'start'\n"
            "$x = $func('mod_GLQS_main', 'rel_actions', $k, 1)\n"
        )
        self.assertEqual(
            build_support.extract_route_calls(text),
            {"item_grant", "start", "rel_actions"},
        )

    def test_missing_route_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            build_support.validate_route_coverage(
                "if $ARGS[0] = 'start':\n"
                "gt 'mod_GLQS_main', 'missing'\n"
            )

    def test_duplicate_simple_route_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "start"):
            build_support.validate_route_definitions(
                "if $ARGS[0] = 'start':\nend\n"
                "if $ARGS[0] = 'start':\nend\n"
            )

    def test_profile_signature_tracks_layout_but_ignores_display_labels(self):
        signature = build_support.profile_schema_signature()
        read_text = Path.read_text

        def changed_label(path, *args, **kwargs):
            text = read_text(path, *args, **kwargs)
            return text.replace('Strength', 'Physical strength') if path.name == '07_stats_data.qsps' else text

        with mock.patch.object(Path, 'read_text', changed_label):
            self.assertEqual(build_support.profile_schema_signature(), signature)

        def changed_order(path, *args, **kwargs):
            text = read_text(path, *args, **kwargs)
            if path.name == '07_stats_data.qsps':
                rows = text.splitlines()
                first = next(i for i, row in enumerate(rows) if '|strength|' in row)
                second = next(i for i, row in enumerate(rows) if '|agility|' in row)
                rows[first], rows[second] = rows[second], rows[first]
                return '\n'.join(rows)
            return text

        with mock.patch.object(Path, 'read_text', changed_order):
            self.assertNotEqual(build_support.profile_schema_signature(), signature)

    def test_navigation_template_requires_one_marker_pair(self):
        with self.assertRaisesRegex(ValueError, "marker pair"):
            build_support.validate_navigation_template(
                "$glqs_nb[] = 'start|Index'\n"
            )

    def test_navigation_registry_must_resolve(self):
        text = (
            "$glqs_nb[] = 'clothing_menu|Clothing'\n"
            "if $glqs_current <> 'clothing_menu': act 'Clothing': "
            "gt 'mod_GLQS_main', 'clothing_menu'\n"
        )
        with self.assertRaisesRegex(ValueError, "no route definitions"):
            build_support.validate_navigation_registry(text, set())

    def test_recurrent_data_rows_are_checked(self):
        good = (
            "$glqs_rc[] = 'bulk|willpower|1|Willpower cost always zero'\n"
            "$glqs_rc[] = 'bulk|no_dream_chance|100|No dream chance'\n"
            "$glqs_rc[] = 'special|drugs_immune|addict|Never get addicted'\n"
        )
        reference = "if $ARGS[0] = 'addict':\nend\n"
        build_support.validate_recurrent_data(good, reference)
        with self.assertRaisesRegex(ValueError, "no 'Vibrator' handler"):
            build_support.validate_recurrent_data(
                "$glqs_rc[] = 'special|sleep_vib|Vibrator|Vibrator'\n", reference
            )
        with self.assertRaisesRegex(ValueError, "on-value"):
            build_support.validate_recurrent_data("$glqs_rc[] = 'bulk|mood|yes|Mood'\n")
        with self.assertRaisesRegex(ValueError, "duplicate keys mood"):
            build_support.validate_recurrent_data(
                "$glqs_rc[] = 'bulk|mood|1|Mood'\n$glqs_rc[] = 'bulk|mood|1|Mood'\n"
            )

    def test_recurrent_individual_toggle_needs_displayed_state(self):
        def menu(table):
            return (
                "if $ARGS[0] = 'recurrent':\n"
                f"$glqs_tbl2 = \"{table}\"\n"
                "if $ARGS[0] = 'recurrent_set':\n"
            )

        build_support.validate_recurrent_toggle_contract(
            menu("cheatVars[''std''] = iif(cheatVars[''std''], 0, 1)")
        )
        with self.assertRaisesRegex(ValueError, "std"):
            build_support.validate_recurrent_toggle_contract(
                menu("cheatVars[''std''] = iif(1, 0, 1)")
            )

    def test_consumable_metadata_rejects_unknown_kind_and_duplicates(self):
        def row(kind, key):
            return f"$glqs_con[] = '{kind}|Cat|Label|{key}'\n"

        build_support.validate_consumable_metadata(row("stack", "razor") + row("single", "comb"))
        with self.assertRaisesRegex(ValueError, "unknown roles"):
            build_support.validate_consumable_metadata(row("bulk", "razor"))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            build_support.validate_consumable_metadata(row("stack", "razor") + row("single", "razor"))

    def test_job_ids_match_reference_source(self):
        jobs = build_support.reference_source("jobs_list")
        if jobs is None:
            skip_unless_required("No game source in reference/nightly")
        build_support.validate_job_ids(
            (build_support.SRC_DIR / build_support.JOBS_DATA_FILE).read_text(encoding="utf-8"),
            jobs,
        )

    def test_job_ids_reject_mismatch(self):
        with self.assertRaisesRegex(ValueError, "Job ID mismatch"):
            build_support.validate_job_ids(
                "$glqs_jb[] = 'city_office_secretary|Office Secretary'\n",
                "if $ARGS[0] = 'city_office_cleaner':\nend\n",
            )


class ReferenceTests(unittest.TestCase):
    def test_every_file_names_the_same_pin(self):
        root = Path(__file__).parent.parent
        for name in (".github/workflows/build.yml", "AGENTS.md", "CLAUDE.md", "REQUIREMENTS.md"):
            with self.subTest(name=name):
                commits = set(re.findall(r"\b[0-9a-f]{40}\b", (root / name).read_text(encoding="utf-8")))
                self.assertEqual(commits, {build_support.REFERENCE_COMMIT})

    def test_locations_are_found_in_any_subfolder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in ("locations/top.qsrc", "locations/a/b/deep.qsrc"):
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text(f"# {path}\n", encoding="utf-8")
            with mock.patch.object(build_support, "REFERENCE_ROOT", root):
                self.assertIn("deep.qsrc", build_support.reference_source("deep"))
                self.assertIn("top.qsrc", build_support.reference_source("top"))
                self.assertIsNone(build_support.reference_source("absent"))

    def test_a_required_reference_cannot_be_missing(self):
        text = assemble_real_tree()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.multiple(
            build_support, REFERENCE_ROOT=Path(tmp), REQUIRE_REFERENCE=True
        ):
            with self.assertRaisesRegex(ValueError, "No game source"):
                build_support.validate_assembled(text)
            with self.assertRaises(AssertionError):
                skip_unless_required("missing")

    def test_a_missing_reference_is_reported_when_optional(self):
        text = assemble_real_tree()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.multiple(
            build_support, REFERENCE_ROOT=Path(tmp), REQUIRE_REFERENCE=False
        ), redirect_stdout(io.StringIO()) as out:
            build_support.validate_assembled(text)
        self.assertIn("Game variable check skipped", out.getvalue())


class LintTests(unittest.TestCase):
    def test_apostrophe_in_comment(self):
        self.assertEqual(build_support.lint_apostrophes_in_comments("!! the players room\n"), [])
        self.assertEqual(build_support.lint_apostrophes_in_comments("!! it''s escaped\n"), [])
        self.assertTrue(build_support.lint_apostrophes_in_comments("\t!! the player's room\n"))

    def test_non_ascii(self):
        self.assertEqual(build_support.lint_non_ascii("\t'plain - text'\n"), [])
        self.assertTrue(build_support.lint_non_ascii("!! smart \u2014 punctuation"))

    def test_unbalanced_template_markers(self):
        self.assertEqual(build_support.lint_unbalanced_template_markers("'a <<b>> c'\n"), [])
        self.assertTrue(
            build_support.lint_unbalanced_template_markers("'foo<<bar[' + $k + ']>>'\n")
        )

    def test_unbalanced_template_markers_after_a_quoted_apostrophe(self):
        lint = build_support.lint_unbalanced_template_markers
        for before in ("""$x = $replace($x, "'", '&#39;')""", """!! Say "it's" here"""):
            with self.subTest(before=before):
                self.assertEqual(lint(before + "\n$y = 'a <<b'\n"), [(2, "$y = 'a <<b'")])
        self.assertEqual(lint('$x = "a <<b"\n'), [(1, '$x = "a <<b"')])

    def test_unbalanced_template_markers_are_found_in_the_whole_mod(self):
        planted = []
        lines = []
        for line in assemble_real_tree().splitlines():
            lines.append(line)
            if line.strip() == "end":
                lines.append("$glqs_planted = 'a <<b'")
                planted.append(len(lines))
        self.assertGreater(len(planted), 300)
        found = build_support.lint_unbalanced_template_markers("\n".join(lines) + "\n")
        self.assertEqual([lineno for lineno, _ in found], planted)

    def test_empty_template_markers(self):
        self.assertEqual(build_support.lint_empty_template_markers("'<<x>>'\n"), [])
        self.assertTrue(build_support.lint_empty_template_markers("'<< >>'\n"))

    def test_unexpanded_markers(self):
        filled = "\t!! GLQS_X_BEGIN\n\tact 'A': gt 'a'\n\t!! GLQS_X_END\n"
        empty = "\t!! GLQS_X_BEGIN\n\t!! GLQS_X_END\n"
        self.assertEqual(build_support.lint_unexpanded_markers(filled), [])
        self.assertEqual(build_support.lint_unexpanded_markers(empty), [(1, "GLQS_X")])

    def test_numeric_variable_from_string_arg_slot(self):
        lint = build_support.lint_numeric_arg_from_string_slot
        for line in ("\tidx = $ARGS[3]", "\tIdx = $ARGS[3]", "\tlocal idx = $ARGS[3]"):
            with self.subTest(line=line):
                self.assertTrue(lint(line))
        for line in ("\t$idx = $ARGS[3]", "\tidx = ARGS[3]", "\tidx = val($ARGS[3])"):
            with self.subTest(line=line):
                self.assertEqual(lint(line), [])

    def test_version_mismatch(self):
        mod_info = "$mod_info[1] = '03700'\n"
        self.assertIsNone(
            build_support.lint_version_mismatch(mod_info + "'<b>Version 0.37.0 - Current</b>'\n")
        )
        self.assertEqual(
            build_support.lint_version_mismatch(mod_info + "'<b>Version 0.37.1 - Current</b>'\n"),
            ("0.37.0", "0.37.1"),
        )
        self.assertEqual(
            build_support.lint_version_mismatch(mod_info),
            ("0.37.0", "not found"),
        )

    def test_block_balance(self):
        self.assertEqual(build_support.lint_block_balance("if x:\n\tact 'A':\n\tend\nend\n")[0], 0)
        self.assertEqual(build_support.lint_block_balance("if x:\n")[0], 1)

    def test_extra_end_cannot_cancel_an_unclosed_block(self):
        for text in ("end\nif x:\n", "end\nif x:\nend\nif y:\n"):
            with self.subTest(text=text):
                self.assertTrue(build_support._block_balance_hits(text))


class QspRuntimeTests(unittest.TestCase):
    GAME_LOCATIONS = (
        "lover", "pain", "math", "shortgs", "money", "cheatmenu_din", "core_library", "mod_system",
    )

    @classmethod
    def setUpClass(cls):
        cls.modules = build_support.BUILD_DIR / "tooling" / "node_modules"
        engine = cls.modules / "@qsp" / "wasm-engine" / "package.json"
        converters = cls.modules / "@qsp" / "converters" / "package.json"
        if not shutil.which("node") or not engine.exists() or not converters.exists():
            skip_unless_required("QSP runtime tests need Node, @qsp/wasm-engine and @qsp/converters in build/tooling")
        if not build_support.reference_files(build_support.REFERENCE_ROOT):
            skip_unless_required("QSP runtime tests need the pinned game source in reference/nightly")
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.source = Path(cls.temp.name) / "GLQS.qsps"
        cls.source.write_text(assemble_real_tree(), encoding="utf-8")

    def run_qsp(self, assertions, extra_locations=(), extra_code=""):
        # Keep relationship bookkeeping and pain formulas real; isolate NPC
        # descriptions, phone schedules and rendering from the full game.
        harness = r"""
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
const [source, , fixture, extraCode, ...gameFiles] = process.argv.slice(1);
const oldPreset = JSON.parse(fs.readFileSync(fixture, 'utf8'));
// Resolve through package.json exports so a renamed dist file cannot skip the suite.
const { initQspEngine } = await import('@qsp/wasm-engine');
const { readQsps, writeQsp } = await import('@qsp/converters');
const fixtures = `# test_start
--- test_start ---
# stat
--- stat ---
# themes
--- themes ---
# npcStat
$npcID = $ARGS[0]
--- npcStat ---
# telefon
--- telefon ---
# lover_call
--- lover_call ---
# npc_relationship
if $ARGS[0] = 'set': npc_rel[$ARGS[1]] = ARGS[2]
--- npc_relationship ---
# drugs
--- drugs ---
# body
--- body ---
# archetypes
test_archetype_updates += 1
--- archetypes ---
# washer
test_washes += 1
--- washer ---
`;
const real = gameFiles.map(file => fs.readFileSync(file, 'utf8')).join('\n');
// A test that asks for the real location gets it in place of the stub.
const given = new Set(gameFiles.map(file => path.basename(file, '.qsrc')));
const stubs = fixtures.split(/^(?=# )/m).filter(stub => !given.has(stub.match(/^# (\S+)/)[1])).join('');
const binary = writeQsp(readQsps(stubs + extraCode + fs.readFileSync(source, 'utf8') + real));
const wasm = fs.readFileSync(fileURLToPath(import.meta.resolve('@qsp/wasm-engine/qsp-engine.wasm')));
const api = await initQspEngine(wasm);
let actions = [];
const errors = [];
const inputs = [];
const messages = [];
let mainText = '';
api.on('actions_changed', value => { actions = value; });
api.on('main_changed', value => { mainText = value; });
api.on('input', (prompt, respond) => {
    assert.ok(inputs.length, `Unexpected input: ${prompt}`);
    respond(inputs.shift());
});
api.on('msg', (text, closed) => { messages.push(text); closed(); });
api.on('error', error => { errors.push(`${error.description} at ${error.location}:${error.line}`); });
const typed = name => /^[$#%]/.test(name) ? name : `#${name}`;
const readVar = name => api.readVariable(typed(name));
const readAt = (name, index) => api.readVariableByIndex(typed(name), index);
const exec = async code => { await api.execCode(code); assert.deepEqual(errors, [], code); };
const keyed = (name, key) => api.readVariableByKey(typed(name), key);
const click = async name => {
    const index = actions.findIndex(action => action.name === name);
    assert.notEqual(index, -1, `Missing action: ${name}`);
    await api.selectAction(index);
    await api.execSelectedAction();
    assert.deepEqual(errors, [], name);
};
const link = async label => {
    const matches = [...mainText.matchAll(/href="exec: ([^"]*)">([^<]*)<\/a>/g)];
    const match = matches.find(entry => entry[2] === label);
    assert.ok(match, `Missing link: ${label}`);
    await exec(match[1].replaceAll('&amp;', '&'));
};
// Presets are longer than the engine accepts in one input or one statement.
const setText = async (name, text) => {
    await exec(`${name} = ''`);
    for (let i = 0; i < text.length; i += 100) {
        inputs.push(text.slice(i, i + 100));
        await exec(`${name} += $input('test')`);
    }
};
const dating = () => exec("killall & $lover[0] = 'A1' & $npc_rel_type['A1'] = 'dating' & stat['dating_current'] = 1 & stat['total_lovers_current'] = 1 & gt 'mod_GLQS_main', 'rel_status', 'A1'");
await api.openGame(binary);
await api.restartGame();
assert.deepEqual(errors, []);
"""
        files = build_support.reference_files(build_support.REFERENCE_ROOT)
        game_files = [str(files[name]) for name in (*self.GAME_LOCATIONS, *extra_locations)]
        completed = subprocess.run(
            ["node", "--input-type=module", "-e", harness + assertions,
             str(self.source), str(self.modules), str(OLD_PRESET), extra_code, *game_files],
            capture_output=True, text=True, timeout=30,
            cwd=str(self.modules.parent),
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_ending_dating_updates_counts_without_accumulating(self):
        self.run_qsp(r"""
await dating();
for (let repeat = 0; repeat < 3; repeat++) {
    await click('Clear / End Relationship');
    assert.equal(keyed('$npc_rel_type', 'A1'), 'ex-dating');
    assert.equal(keyed('stat', 'dating_current'), 0);
    assert.equal(keyed('stat', 'total_lovers_current'), 0);
    assert.equal(actions.some(action => action.name === 'Clear / End Relationship'), false);
    await click('Set to Dating');
    assert.equal(keyed('stat', 'dating_current'), 1);
    assert.equal(keyed('stat', 'total_lovers_current'), 1);
}
""")

    def test_changing_dating_keeps_one_current_relationship(self):
        self.run_qsp(r"""
for (const [label, type, counter] of [
    ['Boyfriend', 'boyfriend', 'boyfriends_current'],
    ['Girlfriend', 'girlfriend', 'girlfriends_current'],
    ['Fuckbuddy', 'fuckbuddy', 'fuckbuddies_current'],
    ['Sugar Daddy', 'sugar_daddy', 'sugardaddies_current'],
]) {
    await dating();
    await click(`Set to ${label}`);
    assert.equal(keyed('$npc_rel_type', 'A1'), type);
    assert.equal(keyed('stat', 'dating_current'), 0, label);
    assert.equal(keyed('stat', counter), 1, label);
    assert.equal(keyed('stat', 'total_lovers_current'), 1, label);
    await click('Clear / End Relationship');
    assert.equal(keyed('stat', counter), 0, label);
    assert.equal(keyed('stat', 'total_lovers_current'), 0, label);
}
""")

    def test_clear_all_pain_clears_non_array_sources(self):
        self.run_qsp(r"""
for (const causes of ["vgape = 5", "agape = 5", "spanked = 2", "pain['ribs'] = 8 & vgape = 3 & agape = 4 & spanked = 1"]) {
    await exec(`killall & gs 'pain' & ${causes} & gs 'pain', 'calc' & gt 'mod_GLQS_main', 'lifestyle_menu'`);
    assert.ok(keyed('pain', 'total') > 0, causes);
    await click('Clear All Pain');
    assert.equal(keyed('pain', 'total'), 0, causes);
    assert.equal(keyed('pain', 'damage'), 0, causes);
    await exec("gs 'pain', 'calc'");
    assert.equal(keyed('pain', 'total'), 0, causes);
}
""")

    def test_granted_phone_plans_survive_an_earlier_lapsed_plan(self):
        self.run_qsp(r"""
const night = async () => await exec("day = 13 & daystart = 113 & gs 'internet_mobile', 'check_subscription_actions'");
for (const plan of ['mobile', 'monthly_calls']) {
    await exec(`killall & day = 12 & daystart = 100 & karta = 0 & gs 'internet_mobile', 'buy_subscription', '${plan}', 1200, 0`);
    await exec("gs 'internet_mobile', 'check_subscription_actions'");
    assert.equal(keyed('subscription', `${plan}-suspension_day`), 105, plan);
    await night();
    assert.equal(keyed('subscription', plan), 0, `${plan} should have lapsed`);
    await exec("gt 'mod_GLQS_main', 'lifestyle_menu'");
    await click('Grant Unlimited Phone Plans');
    await night();
    for (const granted of ['mobile', 'monthly_calls']) assert.equal(keyed('subscription', granted), 1, granted);
}
""", extra_locations=("internet_mobile", "_difficulty", "string", "wrap"), extra_code="# homes_properties\n--- homes_properties ---\n")

    def test_clear_addiction_ends_nicotine_addiction(self):
        self.run_qsp(r"""
const shown = async () => { await exec("killvar 'test_status' & gs 'drugs', 'compute_stat_display'"); return ['drug_cig_addict', 'drug_cig_withdraw'].filter(key => keyed('test_status', key)); };
const days = async count => { for (let hour = 0; hour < count * 24; hour++) await exec("gs 'drugs', 'cigarette_hourly_events'"); };
await exec("killall & totminut = 100 & drugVars['cigarettes_used'] = 30 & drugVars['cigarettes_ever'] = 200");
assert.deepEqual(await shown(), ['drug_cig_addict']);
await days(2);
assert.deepEqual(await shown(), ['drug_cig_withdraw']);
await exec("gt 'mod_GLQS_main', 'recurrent'");
await click('Clear Addiction Levels');
assert.deepEqual(await shown(), []);
await days(2);
assert.equal(keyed('drugVars', 'cigarettes_need'), 0);
assert.deepEqual(await shown(), []);
""", extra_locations=("drugs",), extra_code="""# mood
--- mood ---
# stat_display_compute
if $ARGS[0] = 'queue_msg': test_status[$ARGS[1]] = 1
--- stat_display_compute ---
""")

    def test_clear_arrest_record_is_offered_for_everything_it_clears(self):
        self.run_qsp(r"""
const offered = async () => { await exec("gt 'mod_GLQS_main', 'money_menu'"); return actions.some(action => action.name === 'Clear Arrest Record'); };
await exec('killall');
assert.equal(await offered(), false);
const counters = ['legal_fine', 'fine_deadline', 'missed_fine_deadlines', 'missed_court_dates', 'arrest_gameover_flag',
    'shoplift_booked', 'prostitution_booked', 'public_indecency_booked', 'shoplift_booked_pav', 'prostitution_booked_pav'];
for (const cause of [
    ...counters.map(key => `policeQW['${key}'] = 1`),
    "policeQW_courtletter_dates[] = 120 & $policeQW_courtletter_subjects[] = 'fine'",
    "policeQW_courthearing_dates[] = 120 & $policeQW_courthearing_subjects[] = 'shoplift'",
]) {
    await exec(`killall & ${cause}`);
    assert.ok(await offered(), cause);
    await click('Clear Arrest Record');
    for (const key of counters) assert.equal(keyed('policeQW', key), 0, cause);
    await exec("test_left = arrsize('policeQW_courtletter_dates') + arrsize('$policeQW_courtletter_subjects') + arrsize('policeQW_courthearing_dates') + arrsize('$policeQW_courthearing_subjects')");
    assert.equal(readVar('test_left'), 0, cause);
    assert.equal(await offered(), false, cause);
}
""")

    def test_marrying_a_date_replaces_the_relationship_count(self):
        self.run_qsp(r"""
for (const [gender, type, counter, spouse] of [
    [1, 'husband', 'husbands_current', '$husID'],
    [2, 'wife', 'wifes_current', '$wifID'],
]) {
    await dating();
    await exec(`$test_link = $func('mod_GLQS_main', 'rel_actions', 'A1', ${gender})`);
    const link = readVar('$test_link').match(/href="exec: ([^"]*)">Marry/);
    assert.ok(link, type);
    await exec(link[1]);
    assert.equal(keyed('$npc_rel_type', 'A1'), type);
    assert.equal(readVar(spouse), 'A1');
    assert.equal(keyed('stat', 'dating_current'), 0);
    assert.equal(keyed('stat', counter), 1);
    assert.equal(keyed('stat', 'total_lovers_current'), 1);
    await exec(`$test_link = $func('mod_GLQS_main', 'rel_actions', 'A1', ${gender})`);
    const divorce = readVar('$test_link').match(/href="exec: ([^"]*)">Divorce/);
    assert.ok(divorce, type);
    await exec(divorce[1]);
    assert.equal(readVar(spouse), '');
    assert.equal(keyed('stat', counter), 0);
    assert.equal(keyed('stat', 'total_lovers_current'), 0);
}
""")

    def test_marrying_from_any_relationship_moves_the_lover_between_counts(self):
        self.run_qsp(r"""
for (const [label, counter] of [
    ['Dating', 'dating_current'],
    ['Boyfriend', 'boyfriends_current'],
    ['Fuckbuddy', 'fuckbuddies_current'],
    ['Sugar Daddy', 'sugardaddies_current'],
]) {
    await exec("killall & $lover[0] = 'A1' & gt 'mod_GLQS_main', 'rel_status', 'A1'");
    await click(`Set to ${label}`);
    assert.equal(keyed('stat', counter), 1, label);
    await exec("$test_link = $func('mod_GLQS_main', 'rel_actions', 'A1', 1)");
    await exec(readVar('$test_link').match(/href="exec: ([^"]*)">Marry/)[1]);
    assert.equal(keyed('stat', counter), 0, label);
    assert.equal(keyed('stat', 'husbands_current'), 1, label);
    assert.equal(keyed('stat', 'total_lovers_current'), 1, label);
}
""")

    def test_full_restore_fills_every_bar_to_its_maximum(self):
        self.run_qsp(r"""
await exec("killall & pcs_health_max = 640 & pcs_stamina_max = 530 & pcs_willpower_max = 180 & pcs_mana_max = 410 & pcs_health = 2 & pcs_stamina = 3 & pcs_willpower = 4 & pcs_mana = 5 & pcs_food = 6 & pcs_water = 7 & gt 'mod_GLQS_main', 'health_menu'");
await click('Full Restore Everything');
for (const [name, value] of Object.entries({
    pcs_health: 640, pcs_stamina: 530, pcs_willpower: 180, pcs_mana: 410, pcs_sleep: 100, pcs_mood: 100, pcs_food: 100, pcs_water: 200,
})) assert.equal(readVar(name), value, name);
assert.ok(mainText.includes('640 / 640'));
""")

    def test_max_all_raises_every_listed_skill(self):
        self.run_qsp(r"""
await exec("killall & pcs_willpower_max = 90 & gt 'mod_GLQS_main', 'stats_menu'");
await click('Max All Skills & Attributes');
await exec("gs 'mod_GLQS_main', 'stats_data'");
const count = api.readVariableSize('$glqs_st');
assert.ok(count > 40);
for (let i = 0; i < count; i++) {
    const [, kind, key] = readAt('$glqs_st', i).split('|');
    if (kind === 'lvl') assert.equal(keyed('skill_lvl', key), 100, key);
}
assert.equal(readVar('pcs_willpower_max'), 150);
""")

    def bedroom(self, name="city_apartment_bedroom"):
        """A stand-in room that identifies itself with the game's own calls."""
        source = build_support.reference_source(name)
        calls = re.findall(r"(?m)^\s*(gs 'core_library', 'setloc(?:type)?',.*)$", source)
        self.assertEqual(len(calls), 2, name)
        return f"# {name}\n" + "\n".join(calls) + f"\ngs 'mod_GLQS'\n--- {name} ---\n"

    def test_home_bedroom_offers_the_menu_and_returns_to_it(self):
        self.run_qsp(r"""
const open = async (room = 'city_apartment_bedroom') => { await exec(`gt '${room}'`); return mainText.includes('>Quick Setup</a>'); };
await exec("killall & $home['current'] = 'city_apartment'");
assert.ok(await open());
await link('Quick Setup');
assert.equal(keyed('$location_type', 'class'), 'event');
await click('Return');
assert.equal(readVar('$loc'), 'city_apartment_bedroom');
assert.equal(keyed('$location_type', 'class'), 'bedroom');
assert.equal(await open('city_apartment_kitchen'), false);
await exec("$home['current'] = 'parents_home'");
assert.equal(await open(), false);
await exec("$home['current'] = 'city_apartment' & cheatVars['cheatsp'] = 0");
assert.equal(await open(), false);
await exec("cheatVars['cheatsp'] = 1 & opPRE = 1");
assert.equal(await open(), false);
""", ("homes_properties", "homes_properties_attr"), self.bedroom() + self.bedroom("city_apartment_kitchen"))

    def test_leaving_goes_home_when_the_saved_room_was_renamed(self):
        self.run_qsp(r"""
for (const saved of ["$glqs_ret_loc = 'bedr' & $glqs_saved_loc = 'bedr'", "$shopreturn = 'bedr' & $loc = 'mod_GLQS_main'"]) {
    await exec(`killall & $home['current'] = 'city_apartment' & ${saved}`);
    await exec("gs 'mod_GLQS_main', 'leave'");
    assert.equal(readVar('$loc'), 'city_apartment_bedroom', saved);
    assert.ok(mainText.includes('>Quick Setup</a>'), saved);
}
""", ("homes_properties", "homes_properties_attr"), self.bedroom())

    def test_restock_preserves_larger_stacks_and_set_all_still_sets(self):
        self.run_qsp(r"""
await exec("killall & mc_inventory['normal_condoms'] = 2000 & mc_inventory['shampoo'] = 12 & mc_inventory['unlisted_test_item'] = 7 & gt 'mod_GLQS_main', 'consumables_menu'");
for (let repeat = 0; repeat < 2; repeat++) {
    await click('Restock to at Least 1,000');
    assert.equal(keyed('mc_inventory', 'normal_condoms'), 2000);
    assert.equal(keyed('mc_inventory', 'shampoo'), 1000);
    assert.equal(keyed('mc_inventory', 'razor'), 1000);
    assert.equal(keyed('mc_inventory', 'mag_porn'), 1);
    assert.equal(keyed('mc_inventory', 'unlisted_test_item'), 7);
}
await click('Set All to 100');
assert.equal(keyed('mc_inventory', 'normal_condoms'), 100);
assert.equal(keyed('mc_inventory', 'shampoo'), 100);
assert.equal(keyed('mc_inventory', 'mag_porn'), 1);
assert.equal(keyed('mc_inventory', 'unlisted_test_item'), 7);
""")

    def test_individual_stats_validate_input_and_use_upstream_progression(self):
        self.run_qsp(r"""
await exec("killall & skill_lvl['strength'] = 20 & skill_lvl['intelligence'] = 30 & pcs_willpower_max = 150");
inputs.push('bad', '-1', '101', '72');
await exec("gs 'mod_GLQS_main', 'stat_edit', 0");
assert.equal(keyed('skill_lvl', 'strength'), 72);
assert.ok(keyed('skill_exp', 'strength') > 0);
assert.equal(keyed('skill_lvl', 'intelligence'), 30);
assert.equal(messages.length, 3);
inputs.push('0');
await exec("gs 'mod_GLQS_main', 'stat_edit', 3");
assert.equal(keyed('skill_lvl', 'intelligence'), 0);
inputs.push('');
await exec("gs 'mod_GLQS_main', 'stat_edit', 0");
assert.equal(keyed('skill_lvl', 'strength'), 72);
inputs.push('49', '180');
await exec("gs 'mod_GLQS_main', 'stat_edit', 10");
assert.equal(readVar('pcs_willpower_max'), 180);
""")

    def test_custom_inventory_and_category_restock_are_scoped(self):
        self.run_qsp(r"""
await exec("killall & mc_inventory['normal_condoms'] = 2500 & mc_inventory['shampoo'] = 12 & mc_inventory['unlisted_test_item'] = 7");
inputs.push('2147483648', '0');
await exec("gs 'mod_GLQS_main', 'consumable_edit', 1");
assert.equal(keyed('mc_inventory', 'normal_condoms'), 0);
inputs.push('');
await exec("gs 'mod_GLQS_main', 'consumable_edit', 1");
assert.equal(keyed('mc_inventory', 'normal_condoms'), 0);
await exec("gs 'mod_GLQS_main', 'consumables', 1000, 1, 'Medical / Hygiene'");
assert.equal(keyed('mc_inventory', 'shampoo'), 1000);
assert.equal(keyed('mc_inventory', 'normal_condoms'), 0);
assert.equal(keyed('mc_inventory', 'unlisted_test_item'), 7);
""")

    def test_custom_money_preserves_exact_amounts_and_closed_accounts(self):
        self.run_qsp(r"""
await exec('killall & money = 999000000 & money_overflow = 123');
inputs.push('999999999');
await exec("gs 'mod_GLQS_main', 'money_custom', 'cash'");
assert.equal(readVar('money') + 1000000 * readVar('money_overflow'), 2121999999);
await exec("gs 'mod_GLQS_main', 'money_add', 'bank', 500");
assert.equal(readVar('karta'), 0);
await exec('bankAccount = 1 & bankDebtLimit = 1000 & karta = 1200');
inputs.push('600');
await exec("gs 'mod_GLQS_main', 'money_custom', 'bank'");
assert.equal(readVar('karta') - readVar('bankDebtLimit'), 800);
inputs.push('');
await exec("gs 'mod_GLQS_main', 'money_custom', 'bank'");
assert.equal(readVar('karta') - readVar('bankDebtLimit'), 800);
""")

    def test_favorites_pin_execute_and_survive_save_reload(self):
        self.run_qsp(r"""
await exec("killall & gt 'mod_GLQS_main', 'favorites'");
await link('Pin');
assert.equal(keyed('glqs_favorites', 'restore'), 1);
const save = await api.saveGame();
assert.ok(save);
await exec("killvar 'glqs_favorites'");
await api.loadSave(save);
assert.equal(keyed('glqs_favorites', 'restore'), 1);
await exec("pcs_health_max = 100 & pcs_stamina_max = 120 & pcs_willpower_max = 180 & pcs_health = 2 & gt 'mod_GLQS_main', 'start'");
await link('Full Restore Everything');
assert.equal(readVar('pcs_health'), 100);
assert.equal(readVar('pcs_stamina'), 120);
await exec("gt 'mod_GLQS_main', 'favorites'");
await link('Unpin');
assert.equal(keyed('glqs_favorites', 'restore'), 0);
""")

    def test_presets_apply_selected_parts_and_preserve_cheat_side_effects(self):
        self.run_qsp(r"""
await exec("killall & skill_lvl['strength'] = 35 & skill_lvl['intelligence'] = 60 & pcs_willpower_max = 180 & money = 500 & bankAccount = 1 & bankDebtLimit = 50 & karta = 950 & mc_inventory['shampoo'] = 17 & cheatVars['sleep_vib'] = 1 & cheatVars['clothes_dirt'] = 1 & cheatVars['drugs_immune'] = 1 & cheatVars['no_dream_chance'] = 100 & cheatVars['bimbo'] = 1 & cheatVars['no_periods'] = 1 & gs 'mod_GLQS_main', 'preset_capture' & $test_preset = $glqs_preset_export");
await exec("skill_lvl['strength'] = 5 & skill_lvl['intelligence'] = 6 & pcs_willpower_max = 50 & money = 22 & mc_inventory['shampoo'] = 99 & glqs_preset_stats = 1 & gs 'mod_GLQS_main', 'preset_apply', $test_preset");
assert.equal(keyed('skill_lvl', 'strength'), 35);
assert.equal(keyed('skill_lvl', 'intelligence'), 60);
assert.equal(readVar('pcs_willpower_max'), 180);
assert.equal(readVar('money'), 22);
assert.equal(keyed('mc_inventory', 'shampoo'), 99);
await exec("glqs_preset_stats = 0 & glqs_preset_inventory = 1 & gs 'mod_GLQS_main', 'preset_apply', $test_preset");
assert.equal(keyed('mc_inventory', 'shampoo'), 17);
await exec("glqs_preset_inventory = 0 & glqs_preset_funds = 1 & bankDebtLimit = 100 & karta = 200 & gs 'mod_GLQS_main', 'preset_apply', $test_preset");
assert.equal(readVar('money'), 500);
assert.equal(readVar('karta') - readVar('bankDebtLimit'), 900);
assert.equal(readVar('bankDebtLimit'), 100);
await exec("glqs_preset_funds = 0 & glqs_preset_cheats = 1 & killvar 'cheatVars' & gs 'mod_GLQS_main', 'preset_apply', $test_preset");
assert.equal(keyed('cheatVars', 'sleep_vib'), 1);
assert.equal(keyed('sleepVars', 'bedVibrator'), 1);
assert.equal(keyed('cheatVars', 'no_dream_chance'), 100);
assert.equal(keyed('cheatVars', 'bimbo'), 1);
assert.equal(readVar('fertility_cycle'), 6);
assert.equal(readVar('test_washes'), 1);
const archetypeUpdates = readVar('test_archetype_updates');
assert.ok(archetypeUpdates > 0);
await exec("gs 'mod_GLQS_main', 'preset_apply', $test_preset");
assert.equal(readVar('test_washes'), 1);
assert.equal(readVar('test_archetype_updates'), archetypeUpdates);
await exec("glqs_preset_cheats = 0 & glqs_preset_funds = 1 & bankAccount = 0 & gs 'mod_GLQS_main', 'preset_apply', $test_preset");
assert.equal(readVar('bankAccount'), 1);
assert.equal(readVar('bankDebtLimit'), 0);
assert.equal(readVar('karta'), 900);
await exec("bankAccount = 0 & gs 'mod_GLQS_main', 'preset_capture' & $test_closed = $glqs_preset_export & bankAccount = 1 & bankDebtLimit = 100 & karta = 555 & gs 'mod_GLQS_main', 'preset_apply', $test_closed");
assert.equal(readVar('bankAccount'), 1);
assert.equal(readVar('bankDebtLimit'), 100);
assert.equal(readVar('karta'), 555);
""")

    def test_presets_export_import_between_characters_and_survive_reload(self):
        self.run_qsp(r"""
await exec("killall & pcs_willpower_max = 150 & skill_lvl['strength'] = 60 & money = 700 & mc_inventory['shampoo'] = 123 & gt 'mod_GLQS_main', 'preset_detail', 1");
inputs.push('My <preset>');
await click('Capture Current Character into This Slot');
assert.ok(mainText.includes('My &lt;preset&gt;'));
const code = readAt('$glqs_preset_codes', 1);
assert.ok(code.startsWith('GLQS1|'));
await click('Show Export Code');
const parts = [...mainText.matchAll(/<code>([^<]*)<\/code>/g)].map(match => match[1]);
assert.ok(parts.length > 1);
assert.ok(parts.every(part => part.length <= 127));
await exec('killall & glqs_preset_slot = 2');
inputs.push(...parts, 'Imported preset');
await exec("gs 'mod_GLQS_main', 'preset_import'");
assert.equal(readAt('$glqs_preset_codes', 2), code);
assert.equal(readAt('$glqs_preset_names', 2), 'Imported preset');
assert.equal(readVar('money'), 0);
assert.equal(keyed('skill_lvl', 'strength'), 0);
const save = await api.saveGame();
assert.ok(save);
await exec("killvar '$glqs_preset_codes'");
await api.loadSave(save);
assert.equal(readAt('$glqs_preset_codes', 2), code);
await exec("glqs_preset_stats = 1 & glqs_preset_funds = 1 & gs 'mod_GLQS_main', 'preset_apply', $glqs_preset_codes[2]");
assert.equal(keyed('skill_lvl', 'strength'), 60);
assert.equal(readVar('money'), 700);
inputs.push(parts[1]);
await exec("gs 'mod_GLQS_main', 'preset_import'");
assert.equal(readAt('$glqs_preset_codes', 2), code);
inputs.push(parts[0], '');
await exec("gs 'mod_GLQS_main', 'preset_import'");
assert.equal(readAt('$glqs_preset_codes', 2), code);
""")

    def test_presets_reject_invalid_data_before_any_changes(self):
        self.run_qsp(r"""
await exec("killall & pcs_willpower_max = 150 & skill_lvl['strength'] = 40 & money = 700 & gs 'mod_GLQS_main', 'preset_capture'");
const code = readVar('$glqs_preset_export');
for (const invalid of [
    code.replace('GLQS1', 'GLQS2'),
    code.replace('S_strength=40', 'S_strength=999'),
    code.replace('S_strength=40', 'S_strength=-1'),
    code.replace('S_strength=40', 'S_unknown=40'),
    code.replace('S_strength=40', 'S_strength=40|S_strength=40'),
    code.replace('S_strength=40', "S_strength=40 & money = 0"),
    code.replace('S_agility=0', 'S_strength=0'),
    code.replace('T_no_dream_chance=0', 'T_no_dream_chance=55'),
]) {
    await setText('$test_bad_preset', invalid);
    await exec("skill_lvl['strength'] = 3 & money = 11 & glqs_preset_stats = 1 & glqs_preset_funds = 1 & gs 'mod_GLQS_main', 'preset_apply', $test_bad_preset");
    assert.equal(readVar('glqs_preset_valid'), 0, invalid);
    assert.equal(keyed('skill_lvl', 'strength'), 3);
    assert.equal(readVar('money'), 11);
}
""")

    def test_presets_from_0_40_0_apply_from_a_slot(self):
        self.run_qsp(r"""
await exec("killall & pcs_willpower_max = 50");
await setText('$glqs_preset_codes[1]', oldPreset.slot);
await exec("$glqs_preset_names[1] = 'Old build' & gt 'mod_GLQS_main', 'preset_detail', 1");
await exec("glqs_preset_stats = 1 & glqs_preset_inventory = 1 & glqs_preset_cheats = 1 & glqs_preset_funds = 1");
await click('Apply Selected Parts');
assert.deepEqual(messages.filter(text => /invalid|cannot/.test(text)), []);
await exec("gs 'mod_GLQS_main', 'preset_old_keys'");
let skills = 0;
for (const field of oldPreset.slot.split('|').slice(1)) {
    const [name, value] = field.split('=');
    const key = (keyed('$glqs_old_key', name) || name).slice(2);
    if (name === 'S_willpowermax') assert.equal(readVar('pcs_willpower_max'), Number(value));
    else if (name.startsWith('S_')) { assert.equal(keyed('skill_lvl', key), Number(value), name); skills++; }
    else if (name.startsWith('I_')) assert.equal(keyed('mc_inventory', key), Number(value), name);
    else if (name.startsWith('T_')) assert.equal(keyed('cheatVars', key), Number(value), name);
}
assert.equal(skills, 50);
for (const [name, value] of [['strength', 1], ['intelligence', 4], ['singing', 37], ['modeling', 51]]) assert.equal(keyed('skill_lvl', name), value, name);
assert.equal(readVar('money'), 4321);
assert.equal(readVar('karta'), 8765);
assert.equal(readAt('$glqs_preset_codes', 1), oldPreset.slot);
""")

    def test_presets_from_0_40_0_import_with_every_value_in_its_place(self):
        self.run_qsp(r"""
await exec("killall & glqs_preset_slot = 2");
inputs.push(...oldPreset.export, 'Imported');
await exec("gs 'mod_GLQS_main', 'preset_import'");
await exec("gs 'mod_GLQS_main', 'preset_old_keys'");
const renamed = oldPreset.slot.split('|').map(field => {
    const [name, value] = field.split('=');
    return value === undefined ? name : `${keyed('$glqs_old_key', name) || name}=${value}`;
}).join('|');
assert.equal(readAt('$glqs_preset_codes', 2), renamed);
""")

    def test_an_unreadable_preset_slot_is_kept(self):
        self.run_qsp(r"""
const unreadable = oldPreset.slot.replace('S_agil=', 'S_gone=');
await exec("killall & skill_lvl['strength'] = 7 & money = 11");
await setText('$glqs_preset_codes[1]', unreadable);
await exec("$glqs_preset_names[1] = 'Old build' & gt 'mod_GLQS_main', 'preset_detail', 1");
await click('Apply Selected Parts');
await click('Show Export Code');
assert.equal(messages.length, 2);
assert.ok(messages.every(text => text.includes('kept')), messages.join());
assert.equal(keyed('skill_lvl', 'strength'), 7);
assert.equal(readVar('money'), 11);
assert.equal(readAt('$glqs_preset_codes', 1), unreadable);
assert.equal(readAt('$glqs_preset_names', 1), 'Old build');
""")

    def test_large_presets_transfer_without_truncation_or_partial_import(self):
        self.run_qsp(r"""
await exec("killall & pcs_willpower_max = 200 & money = 999999999 & money_overflow = 999999999 & bankAccount = 1 & karta = 999999999 & karta_overflow = 999999999 & gs 'mod_GLQS_main', 'stats' & gs 'mod_GLQS_main', 'consumables', 999999999 & gs 'mod_GLQS_main', 'preset_capture' & glqs_preset_slot = 1 & $glqs_preset_codes[1] = $glqs_preset_export & gt 'mod_GLQS_main', 'preset_export'");
const code = readAt('$glqs_preset_codes', 1);
const parts = [...mainText.matchAll(/<code>([^<]*)<\/code>/g)].map(match => match[1]);
assert.ok(parts.length >= 10);
assert.ok(parts.every(part => part.length <= 127));
await exec('glqs_preset_slot = 2');
inputs.push(...parts, '');
await exec("gs 'mod_GLQS_main', 'preset_import'");
assert.equal(readAt('$glqs_preset_codes', 2), '');
const badParts = [...parts];
badParts[0] = badParts[0].replace(/GLQSC1;[0-9a-f]{16}/, 'GLQSC1;0000000000000000');
inputs.push(...badParts);
await exec("gs 'mod_GLQS_main', 'preset_import'");
assert.equal(readAt('$glqs_preset_codes', 2), '');
inputs.push(...parts, 'Large preset');
await exec("gs 'mod_GLQS_main', 'preset_import'");
assert.equal(readAt('$glqs_preset_codes', 2), code);
""")

    def test_clothing_ownership_filters_and_missing_grants_preserve_owned_items(self):
        self.run_qsp(r"""
await exec("killall & pcs_hips = 90 & allure_swimsuit[1] = 1 & allure_swimsuit_h[1] = 3 & allure_swimsuit_b[1] = 80 & allure_swimsuit_s[1] = 1 & allure_swimsuit_dirt[1] = 7 & gt 'mod_GLQS_main', 'item_picker', 'clo', 'allure_swimsuit', 'allure', 'Swimsuits'");
assert.equal(api.readVariableSize('glqs_plist'), 100);
await link('Owned');
assert.equal(api.readVariableSize('glqs_plist'), 1);
assert.equal(readAt('glqs_plist', 0), 1);
await link('Unowned');
assert.equal(api.readVariableSize('glqs_plist'), 99);
assert.equal(readAt('glqs_plist', 0), 2);
await click('Give Missing (shown)');
assert.equal(readAt('allure_swimsuit', 2), 1);
assert.equal(readAt('allure_swimsuit_h', 1), 3);
assert.equal(readAt('allure_swimsuit_b', 1), 80);
assert.equal(readAt('allure_swimsuit_s', 1), 1);
assert.equal(readAt('allure_swimsuit_dirt', 1), 7);
assert.equal(api.readVariableSize('glqs_plist'), 0);
await click('Reset Sort & Filters');
assert.equal(api.readVariableSize('glqs_plist'), 100);
await exec("allure_swimsuit[2] = 0 & gs 'mod_GLQS_main', 'fill_by_type', 'clo', 'allure_swimsuit', 1");
assert.equal(readAt('allure_swimsuit', 2), 1);
assert.equal(readAt('allure_swimsuit_h', 1), 3);
""", ("clothing", "clothing_attributes", "_attributes_allure_swimsuit", "_shop_icon_image", "_clothing_image"))

    def test_missing_grants_recognize_ownership_for_every_item_type(self):
        self.run_qsp(r"""
for (const [type, key, array] of [
    ['clo', 'allure_swimsuit', 'allure_swimsuit'],
    ['shoe', 'bomba', 'bomba_shoe'],
    ['bra', 'bomba', 'bomba_bras'],
    ['panty', 'bomba', 'bomba_panties'],
    ['body', 'bomba', 'bomba_bodysuits'],
    ['coat', 'bomba', 'bomba_coats'],
    ['purse', 'bomba', 'bomba_purses'],
]) {
    await exec(`killall & ${array}[1] = 1 & ${array}_h[1] = 3 & test_owned = func('mod_GLQS_main', 'item_owned', '${type}', '${key}', 1)`);
    assert.equal(readVar('test_owned'), 1, type);
    await exec(`gs 'mod_GLQS_main', 'item_grant', '${type}', '${key}', 1, 1`);
    assert.equal(readAt(array, 1), 1, type);
    assert.equal(readAt(`${array}_h`, 1), 3, type);
}
""", ("clothing", "shoes", "bras", "panties", "underwear_bodysuits", "coats", "purses"))


if __name__ == "__main__":
    unittest.main()
