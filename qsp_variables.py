"""Find the variables that QSP source uses.

build_support.py compares what GLQS uses with what the pinned game source
uses, so a variable or key the game renames fails the build instead of reading
as 0 in the game. This module only reads source text. It does not know which
names belong to GLQS. A key that is built at run time is not checked here; the
validator checks the GLQS data tables such keys come from.

QSP code also sits inside strings: <<expression>> markers, exec: links, and the
arguments of dynamic, dyneval, killvar and similar. Those are read too. A piece
that is only known at run time becomes HOLE, so a name or key containing it is
reported as dynamic rather than guessed.
"""

import re
from dataclasses import dataclass

HOLE = "\x00"

_STRING = r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\""
_BLOCK = r"\{(?:[^{}'\"]|" + _STRING + r")*\}"
for _ in range(2):
    _BLOCK = r"\{(?:[^{}'\"]|" + _STRING + "|" + _BLOCK + r")*\}"

_TOKEN = re.compile(
    # As in the engine, quotes and braces inside a comment make it continue
    # over several lines. "!" is also the not-equal operator, so it only opens
    # a comment at the start of a statement.
    r"(?P<comment>(?:(?<=[\n&:])|\A)[ \t]*!(?:[^\n'\"{}]|" + _STRING + "|" + _BLOCK + r")*)"
    r"|(?P<label>(?:(?<=\n)|\A)[ \t]*:[^\n&]*)"
    r"|(?P<string>" + _STRING + r")"
    r"|(?P<name>[$#%]?[A-Za-z_\x00][\w.\x00]*)"
    r"|(?P<number>\d+)"
    r"|(?P<line>\n)"
    r"|(?P<op>[-+*/]=|<=|>=|<>|=<|=>|[-+*/=<>&:,()\[\]{}!@])"
)

# Statements, operators and functions of QSP 5.9. A function that returns text
# may also be written with $, so $mid is a function but $loc is a variable.
_STATEMENTS = set(
    "loop while step pl clear clr p nl msg wait act delact del cla cls cmdclear cmdclr menu "
    "settimer dynamic local set let setvar killvar copyarr sortarr scanstr unpackarr addobj add "
    "delobj killobj unselect unsel killall opengame savegame openqst inclib freelib addlib addqst "
    "killqst refint showacts showinput showobjs showstat if else elseif end exit jump gosub gs "
    "goto gt xgoto xgt play close all view and or no obj loc mod".split()
)
_FUNCTIONS = set(
    "desc iif input max min rand rgb getobj dyneval func arrsize arrtype arritem arrpack arrpos "
    "instr isnum trim ucase lcase len mid replace str val arrcomp strcomp strfind strpos countobj "
    "msecscount rnd curloc qspver selobj selact curacts curobjs user_text usrtxt maintxt stattxt "
    "isplay abs sgn".split()
)
_ENGINE_VARIABLES = set(
    "args result disablescroll nosave debug counter ongload ongsave onnewloc onactsel onobjsel "
    "onobjadd onobjdel usercom usehtml bcolor fcolor lcolor fsize fname backimage".split()
)
_ASSIGNMENTS = {"=", "+=", "-=", "*=", "/="}
_CODE_CALLS = {"dynamic", "dyneval"}
# Position of each argument that names a variable, and whether it is written.
_NAME_ARGUMENTS = {
    "arrsize": {0: False}, "arrtype": {0: False}, "arritem": {0: False}, "arrpack": {0: False},
    "arrpos": {0: False}, "arrcomp": {0: False}, "menu": {0: False}, "killvar": {0: False},
    "copyarr": {0: True, 1: False}, "sortarr": {0: False}, "setvar": {0: True},
    "scanstr": {0: True}, "unpackarr": {0: True},
}
_CHAIN_END = {",", ")", "]", "&", ":", "=", "<", ">", "<>", "<=", ">=", "!"}


@dataclass(frozen=True)
class Use:
    """One use of a variable. name is lower case without its type prefix. key is
    the literal text index, None for a number, no index or a run-time index.
    plain is true for a value read or assigned without any index."""

    name: str
    key: str | None
    text: bool
    written: bool
    killed: bool
    line: int
    plain: bool = False

    @property
    def dynamic(self):
        return HOLE in self.name


def _tokens(code):
    found = []
    line = 1
    for match in _TOKEN.finditer(code):
        kind = match.lastgroup
        value = match.group()
        if kind not in ("comment", "label"):
            found.append((kind, value, line))
        line += value.count("\n")
    # A sentinel keeps the look-ahead free of bounds checks.
    found.extend([("end", "", line)] * 4)
    return found


def string_literals(code):
    """Each quoted literal outside comments, with the line it starts on."""
    return [(value, line) for kind, value, line in _tokens(code) if kind == "string"]


def _literal(value):
    quote = value[0]
    return value[1:-1].replace(quote * 2, quote)


def _joined(tokens, start):
    """The text built by 'a' + x + 'b', with HOLE for each part that is not a
    literal, and the positions of the literals that were used."""
    parts = [_literal(tokens[start][1])]
    used = {start}
    at = start + 1
    while tokens[at][1] == "+":
        at += 1
        if tokens[at][0] == "string" and (tokens[at + 1][1] == "+" or tokens[at + 1][1] in _CHAIN_END
                                          or tokens[at + 1][0] in ("line", "end")):
            parts.append(_literal(tokens[at][1]))
            used.add(at)
            at += 1
            continue
        parts.append(HOLE)
        depth = 0
        while tokens[at][0] not in ("line", "end"):
            value = tokens[at][1]
            if depth == 0 and (value == "+" or (tokens[at][0] == "op" and value in _CHAIN_END)):
                break
            if value in ("(", "["):
                depth += 1
            elif value in (")", "]"):
                depth -= 1
            at += 1
    return "".join(parts), used


def _argument(tokens, at):
    """(function or statement, argument number) that the token at is part of."""
    depth = number = 0
    at -= 1
    while at >= 0 and tokens[at][0] != "line":
        kind, value, _ = tokens[at]
        if value in (")", "]"):
            depth += 1
        elif value in ("(", "["):
            if depth == 0:
                before = tokens[at - 1] if at else ("line", "", 0)
                if value == "(" and before[0] == "name":
                    return before[1].lstrip("$#%").lower(), number
                return None, 0
            depth -= 1
        elif depth == 0:
            if value == ",":
                number += 1
            elif value in ("&", ":"):
                break
            elif kind == "name" and value.lower() in _STATEMENTS:
                return value.lower(), number
        at -= 1
    return None, 0


def _text_uses(text, line):
    """Uses inside one string value: <<expression>> markers and exec: links."""

    def marker(match):
        found.extend(uses(match.group(1), line))
        return HOLE

    found = []
    text = re.sub(r"<<(.*?)>>", marker, text, flags=re.DOTALL)
    for match in re.finditer(r"(?P<quote>[\"']?)exec:", text, re.IGNORECASE):
        rest = text[match.end():]
        if match["quote"]:
            rest = rest.split(match["quote"], 1)[0]
        found.extend(uses(rest.replace("&amp;", "&"), line))
    return found, text


def _named(value, line, written=False, killed=False, key=None):
    value = value.strip()
    return Use(value.lstrip("$#%").lower(), key, value.startswith("$"), written, killed, line)


def uses(code, first_line=1):
    """Every variable use in a piece of QSP code, in no particular order."""
    tokens = _tokens(code)
    found = []
    joined = set()
    for at, (kind, value, offset) in enumerate(tokens):
        line = first_line + offset - 1
        if kind == "string" and at not in joined:
            text, used = _joined(tokens, at)
            joined |= used
            inside, plain = _text_uses(text, line)
            found.extend(inside)
            call, number = _argument(tokens, at)
            if call in _CODE_CALLS and number == 0:
                found.extend(uses(plain, line))
            elif call in _NAME_ARGUMENTS and number in _NAME_ARGUMENTS[call]:
                key = None
                if call == "killvar" and tokens[at + 1][1] == "," and tokens[at + 2][0] == "string":
                    key = _literal(tokens[at + 2][1]).lower()
                found.append(_named(plain, line, _NAME_ARGUMENTS[call][number], call == "killvar", key))
        elif kind == "name":
            bare = value.lstrip("$#%").lower()
            if bare in _ENGINE_VARIABLES or bare in _FUNCTIONS:
                continue
            if bare in _STATEMENTS and not value.startswith("$"):
                continue
            if bare == HOLE:
                continue
            key = None
            after = at + 1
            if tokens[after][1] == "[":
                if tokens[after + 1][0] == "string" and tokens[after + 2][1] == "]":
                    key = _literal(tokens[after + 1][1]).lower()
                    if "<<" in key:
                        key = None
                depth = 0
                while tokens[after][0] != "end":
                    depth += {"[": 1, "]": -1}.get(tokens[after][1], 0)
                    after += 1
                    if depth == 0:
                        break
            before = tokens[at - 1] if at else ("line", "\n", 0)
            starts = before[0] == "line" or before[1] in ("&", ":", "{") or (
                before[0] == "name" and before[1].lower() in ("else", "set", "let", "local")
            )
            if key is not None and HOLE in key:
                key = None
            found.append(Use(bare, key, value.startswith("$"),
                             starts and tokens[after][1] in _ASSIGNMENTS, False, line,
                             tokens[at + 1][1] != "["))
    return found


_SHELF_ROW = re.compile(r"\$var_curr_aisle\[[^\]\n]*\]\s*=\s*'(\w+)'")


class GameVariables:
    """The variables a game source tree has. A name counts only when the game
    assigns it somewhere, so a read the game itself forgot to rename does not
    make an old name look valid."""

    def __init__(self, sources):
        self.used = set()
        self.written = set()
        self.keyed = set()
        self.plain_read = set()
        self.plain_written = set()
        self.keys = set()
        self.shelf_keys = set()
        for code in sources:
            for use in uses(code):
                self.used.add(use.name)
                if use.written:
                    self.written.add(use.name)
                if use.plain:
                    (self.plain_written if use.written else self.plain_read).add(use.name)
                if use.key is not None:
                    self.keys.add((use.name, use.key))
                    self.keyed.add(use.name)
            # Shop shelves name the mc_inventory key they sell as plain text,
            # and for some items that is the only place the key appears.
            self.shelf_keys.update(key.lower() for key in _SHELF_ROW.findall(code))


def load_game(root):
    """Read the locations that glife.qproj puts in the game. The saveupdater
    locations are left out because they name the variables they rename away."""
    project = (root / "glife.qproj").read_text(encoding="utf-8")
    listed = {
        name.replace("$", "_").lower() for name in re.findall(r'<Location name="([^"]+)"', project)
    } - {"saveupdater", "saveupdater_old"}
    return GameVariables(
        path.read_text(encoding="utf-8-sig", errors="replace")
        for path in sorted((root / "locations").rglob("*.qsrc"))
        if path.stem.replace("$", "_").lower() in listed
    )
