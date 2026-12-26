import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

import build_support
import qsp_variables
from qsp_variables import GameVariables, uses
from test_build import assemble_real_tree, skip_unless_required


def names(code):
    return {use.name for use in uses(code)}


def keys(code):
    return {(use.name, use.key) for use in uses(code) if use.key is not None}


class UsesTests(unittest.TestCase):
    def test_names_ignore_case_and_type_prefix(self):
        self.assertEqual(names("$Loc = 'x' & HOUR += 1 & %pair = 1"), {"loc", "hour", "pair"})

    def test_statements_functions_and_engine_variables_are_not_variables(self):
        self.assertEqual(names("if $mid($ARGS[0], 1) = '': gs 'stat' & $result = rand(1, 2)"), set())
        # loc() is a function, $loc is one of the game's variables.
        self.assertEqual(names("x = loc('stat')"), {"x"})
        self.assertEqual(names("x = $loc"), {"x", "loc"})

    def test_comments_are_skipped_but_not_equal_is_not_a_comment(self):
        self.assertEqual(names("!! old_name = 1\nx = 1 & ! other_name"), {"x"})
        self.assertEqual(names("if a ! b: c = 1"), {"a", "b", "c"})

    def test_keys_are_literal_or_unknown(self):
        self.assertEqual(keys("skill_lvl['Strength'] = 1"), {("skill_lvl", "strength")})
        self.assertEqual(keys("skill_lvl[$k] = 1 & stat[2] = 1 & npc['<<$k>>'] = 1 & npc['a' + $k] = 1"), set())

    def test_code_inside_strings_is_read(self):
        self.assertEqual(names("'<b><<pcs_health>></b>'"), {"pcs_health"})
        self.assertEqual(
            names("'<a href=\"exec: money = 5 & gt ''stat''\">x</a>'"), {"money"}
        )
        self.assertEqual(names("dynamic 'karta = 1'"), {"karta"})
        self.assertEqual(names("x = dyneval('result = ' + $k + '_lvl')"), {"x", "k", qsp_variables.HOLE + "_lvl"})
        self.assertEqual(names("'plain text = no code'"), set())

    def test_names_passed_as_text_are_read(self):
        self.assertEqual(names("killvar '$npc_name' & n = arrsize('homes')"), {"npc_name", "n", "homes"})
        self.assertEqual(keys("killvar 'pain', 'ribs'"), {("pain", "ribs")})

    def test_writes_are_told_apart_from_reads(self):
        found = {use.name: use.written for use in uses("a = b\nif c = 1: d += 1\nlocal e = 2")}
        self.assertEqual(found, {"a": True, "b": False, "c": False, "d": True, "e": True})


class GameVariableTests(unittest.TestCase):
    GAME = (
        "pcs_health = pcs_health_max & pcs_health_max = 5\n"
        "skill_lvl['strength'] = 1\n"
        "$location_type['class'] = 'bedroom'\n"
        "if never_assigned = 1: pcs_health = 1\n"
        "$var_curr_aisle[] = 'razor'\n"
        "mc_inventory['comb'] = 1\n"
    )

    def problems(self, code, own_names=(), own_keys=()):
        with mock.patch.multiple(build_support, OWN_NAMES=set(own_names), OWN_KEYS=set(own_keys)):
            try:
                build_support.validate_game_variables(code, GameVariables([self.GAME]))
            except ValueError as error:
                return [line[4:] for line in str(error).splitlines()[1:]]
        return []

    def test_current_names_and_keys_pass(self):
        self.assertEqual(self.problems(
            "pcs_health = pcs_health_max & skill_lvl['strength'] = 2\n"
            "if $location_type['class'] = 'bedroom': mc_inventory['razor'] = mc_inventory['comb']\n"
        ), [])

    def test_unknown_names_fail_with_their_line(self):
        self.assertEqual(self.problems("pcs_health = 1\npcs_health = healthmax\n"),
                         ["line 2: the game has no variable healthmax"])
        self.assertEqual(self.problems("'<<stren_lvl>>'\n"), ["line 1: the game has no variable stren_lvl"])

    def test_a_name_the_game_only_reads_is_unknown(self):
        self.assertEqual(self.problems("never_assigned = 1\n"), ["line 1: the game has no variable never_assigned"])

    def test_unknown_keys_fail(self):
        self.assertEqual(self.problems("skill_lvl['stren'] = 1\n"), ["line 1: the game has no skill_lvl['stren']"])

    def test_an_array_used_without_its_key_fails(self):
        self.assertEqual(self.problems("if $location_type = 'bedroom': pcs_health = 1\n"),
                         ["line 1: the game only uses location_type with a key"])

    def test_keys_in_data_tables_are_checked(self):
        for row, missing in (
            ("$glqs_st[] = 'Attributes|lvl|stren|Strength'\n", "skill_lvl['stren']"),
            ("$glqs_st[] = 'Attributes|cap|willpowermax|Willpower'\n", "variable willpowermax"),
            ("$glqs_con[] = 'stack|Cat|Gone|gone_item'\n", "mc_inventory['gone_item']"),
        ):
            with self.subTest(row=row):
                self.assertTrue(any(missing in problem for problem in self.problems(row)))

    def test_own_variables_need_the_prefix_and_an_assignment(self):
        self.assertEqual(self.problems("glqs_total = 1 & pcs_health = glqs_total\n"), [])
        self.assertEqual(self.problems("pcs_health = glqs_totl\n"), ["line 1: glqs_totl is never assigned"])

    def test_own_list_entries_must_be_needed(self):
        self.assertEqual(self.problems("shoparg = 1\n", own_names={"shoparg"}), [])
        self.assertEqual(self.problems("pcs_health = 1\n", own_names={"shoparg"}),
                         ["OWN_NAMES lists shoparg, which GLQS no longer uses"])
        self.assertIn("OWN_NAMES lists pcs_health, which the game uses",
                      self.problems("pcs_health = 1\n", own_names={"pcs_health"}))
        self.assertIn("OWN_KEYS lists skill_lvl['strength'], which the game uses",
                      self.problems("skill_lvl['strength'] = 1\n", own_keys={("skill_lvl", "strength")}))

    def test_a_rename_undone_in_the_real_source_fails(self):
        if not build_support.reference_files(build_support.REFERENCE_ROOT):
            skip_unless_required("No game source in reference/nightly")
        text = assemble_real_tree()
        for new, old in (
            ("pcs_health_max", "healthmax"),
            ("'Attributes|lvl|strength|", "'Attributes|lvl|stren|"),
            ("$location_type['class']", "$locclass"),
        ):
            with self.subTest(old=old), redirect_stdout(io.StringIO()):
                self.assertIn(new, text)
                with self.assertRaisesRegex(ValueError, "do not match the game source"):
                    build_support.validate_assembled(text.replace(new, old))


if __name__ == "__main__":
    unittest.main()
