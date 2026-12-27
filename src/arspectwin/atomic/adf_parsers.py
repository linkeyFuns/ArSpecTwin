"""Strict parsers for documented public ADF07/ADF11/ADF04 basic text formats.

These parsers only extract tabulated values and metadata from the public file
format layouts documented in the ADAS manual appendices. They never infer
missing values, map levels, or apply physical conversion formulas. Synthetic
fixtures verify the documented subset only; compatibility with licensed real
ADAS files remains unverified until written permission and original files are
available.

Two numeric layouts are handled explicitly:

* fixed-column records (ADF04 header, level, control and transition prefix)
  are sliced at the documented column widths before token conversion;
* separated numeric tables (ADF07 grids/rates, ADF11 axes/coefficients and
  ADF04 numeric tails) require whitespace-delimited Fortran-style numeric
  tokens. Adjacent values without whitespace, partial tokens, non-finite
  overflow and nonzero underflow are rejected instead of being silently split.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import pairwise
from math import isfinite
from typing import Literal

_FORTRAN_FLOAT = re.compile(
    r"[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[EeDd][+-]?\d+|[+-]\d{2,3})?"
)
_EXPONENTLESS = re.compile(r"^([+-]?(?:\d+\.\d*|\.\d+|\d+))([+-]\d{2,3})$")


def _fortran_float(token: str, *, context: str) -> float:
    raw = token.strip()
    if not raw:
        raise ValueError(f"{context}: empty numeric token")
    normalized = raw.replace("D", "E").replace("d", "E").replace("e", "E")
    match = _EXPONENTLESS.fullmatch(normalized)
    if match is not None:
        normalized = f"{match.group(1)}E{match.group(2)}"
    try:
        value = float(normalized)
    except ValueError as error:
        raise ValueError(f"{context}: invalid numeric token {token!r}") from error
    if not isfinite(value):
        raise ValueError(f"{context}: numeric value must be finite")
    if value == 0.0:
        mantissa = normalized.split("E", 1)[0]
        if any(digit in "123456789" for digit in mantissa):
            raise ValueError(f"{context}: numeric value underflows to zero: {token!r}")
    return value


def _line_tokens(line: str, *, context: str) -> list[str]:
    parts = line.split()
    if not parts:
        raise ValueError(f"{context}: expected numeric data")
    for part in parts:
        if _FORTRAN_FLOAT.fullmatch(part) is None:
            raise ValueError(f"{context}: invalid numeric token {part!r}")
    return parts


def _strictly_increasing(
    values: tuple[float, ...], *, context: str, allow_single: bool = False,
) -> None:
    minimum = 1 if allow_single else 2
    if len(values) < minimum:
        raise ValueError(f"{context}: requires at least {minimum} grid point(s)")
    if any(left >= right for left, right in pairwise(values)):
        raise ValueError(f"{context}: grid must increase strictly")


def _is_delimiter_line(line: str) -> bool:
    stripped = line.strip()
    return len(stripped) >= 3 and set(stripped) == {"-"}


def _has_unsupported_parent_text(text: str) -> bool:
    # Fortran D/d/E/e exponent markers are numeric; other letters and parentheses
    # indicate parent-card/advanced constructs outside the supported subset.
    return any((ch.isalpha() and ch not in "DdEe") or ch in "()" for ch in text)


@dataclass(frozen=True)
class Adf07Reaction:
    selection: int
    element: str
    initial_charge: int
    final_charge: int
    ionisation_potential_cm1: float
    initial_metastable: int
    final_metastable: int
    temperatures_eV: tuple[float, ...]
    rate_coefficients_cm3_s: tuple[float, ...]


@dataclass(frozen=True)
class Adf07Dataset:
    title: str
    reactions: tuple[Adf07Reaction, ...]
    format: Literal["adf07"] = "adf07"
    temperature_unit: Literal["eV"] = "eV"
    rate_unit: Literal["cm3/s"] = "cm3/s"


_ADF07_SPECIES = re.compile(r"^\s*([A-Za-z]{1,2})\s*\+\s*(\d+)\s*$")
_ADF07_POTENTIAL = re.compile(r"^\s*I\.P\.\s*=\s*(\S+)\s*$")
_ADF07_META = re.compile(r"^\s*(?:ICODE|METI)\s*=\s*(\d+)\s*$")
_ADF07_FINAL = re.compile(r"^\s*(?:FCODE|METF)\s*=\s*(\d+)\s*$")
_ADF07_ISEL = re.compile(r"^\s*ISEL\s*=\s*(\d+)\s*$")


def _read_float_block(
    lines: list[str], start: int, count: int, *, label: str,
) -> tuple[tuple[float, ...], int]:
    values: list[float] = []
    index = start
    while len(values) < count:
        if index >= len(lines):
            raise ValueError(f"ADF07 {label}: file ended before {count} values")
        line = lines[index]
        if not line.strip():
            index += 1
            continue
        tokens = _line_tokens(line, context=f"ADF07 {label}")
        if len(values) + len(tokens) > count:
            raise ValueError(f"ADF07 {label}: line contains more values than declared")
        values.extend(_fortran_float(token, context=f"ADF07 {label}") for token in tokens)
        index += 1
    return tuple(values), index


def parse_adf07(text: str) -> Adf07Dataset:
    """Parse the documented ADF07 NSEL/TEV/SZD layout (eV, cm3/s)."""

    lines = text.splitlines()
    index = 0
    while index < len(lines) and not lines[index].strip():
        index += 1
    if index >= len(lines):
        raise ValueError("ADF07: empty input")
    head = lines[index].strip()
    if "/" not in head:
        raise ValueError("ADF07: header must contain NSEL /TEXT/")
    count_part, _, tail = head.partition("/")
    try:
        reaction_count = int(count_part.strip())
    except ValueError as error:
        raise ValueError("ADF07: NSEL must be an integer") from error
    if reaction_count < 1:
        raise ValueError("ADF07: NSEL must be positive")
    title = tail.rsplit("/", 1)[0].strip() if "/" in tail else tail.strip()
    if not title:
        raise ValueError("ADF07: title must not be empty")
    index += 1
    reactions: list[Adf07Reaction] = []
    selections: set[int] = set()
    for reaction_index in range(reaction_count):
        while index < len(lines) and not lines[index].strip():
            index += 1
        if index >= len(lines):
            raise ValueError(f"ADF07: missing reaction {reaction_index + 1}")
        fields = [field.strip() for field in lines[index].split("/")]
        if len(fields) != 7:
            raise ValueError(
                f"ADF07: reaction header must contain 7 '/'-separated fields, got {len(fields)}"
            )
        initial = _ADF07_SPECIES.fullmatch(fields[0])
        final = _ADF07_SPECIES.fullmatch(fields[1])
        if initial is None or final is None:
            raise ValueError("ADF07: invalid initial/final ion field")
        element = initial.group(1)
        if final.group(1) != element:
            raise ValueError("ADF07: initial and final elements differ")
        initial_charge = int(initial.group(2))
        final_charge = int(final.group(2))
        if final_charge != initial_charge + 1:
            raise ValueError("ADF07: ionisation must increase charge by one")
        try:
            nte = int(fields[2])
        except ValueError as error:
            raise ValueError("ADF07: NTE must be an integer") from error
        if not 1 <= nte <= 24:
            raise ValueError("ADF07: NTE must be within 1..24")
        potential_match = _ADF07_POTENTIAL.fullmatch(fields[3])
        meta_match = _ADF07_META.fullmatch(fields[4])
        final_meta_match = _ADF07_FINAL.fullmatch(fields[5])
        selection_match = _ADF07_ISEL.fullmatch(fields[6])
        if not all((potential_match, meta_match, final_meta_match, selection_match)):
            raise ValueError("ADF07: unsupported reaction header field layout")
        assert potential_match is not None and meta_match is not None
        assert final_meta_match is not None and selection_match is not None
        potential = _fortran_float(potential_match.group(1), context="ADF07 I.P.")
        if potential <= 0.0:
            raise ValueError("ADF07: ionisation potential must be positive")
        selection = int(selection_match.group(1))
        if not 1 <= selection <= reaction_count:
            raise ValueError(f"ADF07: ISEL {selection} is outside 1..NSEL")
        if selection in selections:
            raise ValueError(f"ADF07: duplicate ISEL {selection}")
        if selection != reaction_index + 1:
            raise ValueError("ADF07: ISEL must follow the reaction order 1..NSEL")
        selections.add(selection)
        index += 1
        temperatures, index = _read_float_block(lines, index, nte, label="temperature grid")
        rates, index = _read_float_block(lines, index, nte, label="rate coefficients")
        if any(value <= 0.0 for value in temperatures):
            raise ValueError("ADF07: electron temperatures must be positive")
        _strictly_increasing(
            temperatures, context="ADF07 temperature grid", allow_single=True,
        )
        if any(value < 0.0 for value in rates):
            raise ValueError("ADF07: rate coefficients must be nonnegative")
        reactions.append(Adf07Reaction(
            selection=selection,
            element=element,
            initial_charge=initial_charge,
            final_charge=final_charge,
            ionisation_potential_cm1=potential,
            initial_metastable=int(meta_match.group(1)),
            final_metastable=int(final_meta_match.group(1)),
            temperatures_eV=temperatures,
            rate_coefficients_cm3_s=rates,
        ))
    for trailing in lines[index:]:
        stripped = trailing.strip()
        if stripped and not stripped.startswith("C") and not _is_delimiter_line(trailing):
            raise ValueError("ADF07: unexpected trailing content")
    return Adf07Dataset(title=title, reactions=tuple(reactions))


@dataclass(frozen=True)
class Adf11Block:
    stage: int
    date: str
    log10_coefficients: tuple[tuple[float, ...], ...]


@dataclass(frozen=True)
class Adf11UnresolvedDataset:
    title: str
    nuclear_charge: int
    density_count: int
    temperature_count: int
    stage_min: int
    stage_max: int
    log10_density_cm3: tuple[float, ...]
    log10_temperature_eV: tuple[float, ...]
    blocks: tuple[Adf11Block, ...]
    format: Literal["adf11"] = "adf11"
    resolution: Literal["unresolved"] = "unresolved"
    coefficient_domain: Literal["log10"] = "log10"


class _LineReader:
    def __init__(self, text: str, *, format_name: str) -> None:
        self._lines = text.splitlines()
        self._index = 0
        self._format = format_name

    def next_data_line(self, *, allow_comment: bool = False) -> str:
        while self._index < len(self._lines):
            stripped = self._lines[self._index].strip()
            self._index += 1
            if not stripped or _is_delimiter_line(self._lines[self._index - 1]):
                continue
            if stripped.startswith("C"):
                if allow_comment:
                    continue
                raise ValueError(f"{self._format}: unexpected comment inside data")
            return self._lines[self._index - 1]
        raise ValueError(f"{self._format}: unexpected end of file")

    def read_floats(self, count: int, *, label: str) -> tuple[float, ...]:
        values: list[float] = []
        while len(values) < count:
            try:
                line = self.next_data_line()
            except ValueError as error:
                raise ValueError(f"{self._format} {label}: missing values") from error
            tokens = _line_tokens(line, context=f"{self._format} {label}")
            if len(values) + len(tokens) > count:
                raise ValueError(f"{self._format} {label}: unexpected extra values")
            values.extend(
                _fortran_float(token, context=f"{self._format} {label}") for token in tokens
            )
        return tuple(values)

    def peek_numeric_prefix(self) -> tuple[list[str], int]:
        """Return numeric-only lines before the first block header/comment boundary."""
        numeric_lines: list[str] = []
        token_count = 0
        index = self._index
        while index < len(self._lines):
            raw = self._lines[index]
            index += 1
            stripped = raw.strip()
            if not stripped or _is_delimiter_line(raw):
                continue
            if stripped.startswith("C") or _FORTRAN_FLOAT.sub("", raw).strip():
                break
            numeric_lines.append(raw)
            token_count += len(_FORTRAN_FLOAT.findall(raw))
        return numeric_lines, token_count

    def remaining(self) -> list[str]:
        return self._lines[self._index:]

    def consume_line(self) -> str:
        return self.next_data_line(allow_comment=False)


_ADF11_BLOCK = re.compile(
    r"^\s*-+\s*/\s*Z1\s*=\s*(\d+)\s*/\s*DATE\s*=\s*(.*?)\s*-*\s*$"
)


def parse_adf11(text: str) -> Adf11UnresolvedDataset:
    """Parse unresolved ADF11 blocks; resolved/metastable layouts are rejected."""

    reader = _LineReader(text, format_name="ADF11")
    header = reader.next_data_line(allow_comment=True)
    if "/" not in header:
        raise ValueError("ADF11: header must contain dimensions and its '/TITLE/'")
    dimensions, _, title_raw = header.partition("/")
    parts = dimensions.split()
    if len(parts) != 5:
        raise ValueError("ADF11: header must declare five integer dimensions")
    try:
        iz_max, id_max, it_max, stage_min, stage_max = (int(part) for part in parts)
    except ValueError as error:
        raise ValueError("ADF11: header dimensions must be integers") from error
    if iz_max < 1 or id_max < 2 or it_max < 2:
        raise ValueError("ADF11: invalid dimension header")
    stages = tuple(range(stage_min, stage_max + 1))
    if len(stages) != iz_max or stage_min != 1 or stage_max != iz_max:
        raise ValueError("ADF11: only complete 1..IZMAX unresolved stage tables are supported")
    title = title_raw.strip().strip("/").strip()
    if not title:
        raise ValueError("ADF11: title must not be empty")
    prefix_lines, prefix_tokens = reader.peek_numeric_prefix()
    if prefix_tokens == id_max + it_max:
        pass
    elif (
        prefix_tokens == iz_max + 1 + id_max + it_max
        and prefix_lines
        and all(re.fullmatch(r"[+-]?\d+", token) for token in prefix_lines[0].split())
    ):
        raise ValueError("ADF11: resolved/metastable format is not supported by this parser")
    else:
        raise ValueError("ADF11: invalid density/temperature grid layout")
    log_density = reader.read_floats(id_max, label="log10 density grid")
    log_temperature = reader.read_floats(it_max, label="log10 temperature grid")
    _strictly_increasing(log_density, context="ADF11 log10 density grid")
    _strictly_increasing(log_temperature, context="ADF11 log10 temperature grid")
    blocks: list[Adf11Block] = []
    for expected_stage in stages:
        separator = reader.consume_line()
        if "IPRT" in separator or "IGRD" in separator:
            raise ValueError("ADF11: resolved/metastable format is not supported by this parser")
        match = _ADF11_BLOCK.fullmatch(separator)
        if match is None:
            raise ValueError(f"ADF11: invalid block header for stage {expected_stage}")
        stage = int(match.group(1))
        if stage != expected_stage:
            raise ValueError(f"ADF11: expected stage {expected_stage}, got {stage}")
        flat = reader.read_floats(
            it_max * id_max, label=f"block Z1={stage} log10 coefficients",
        )
        rows = tuple(
            flat[row * id_max:(row + 1) * id_max] for row in range(it_max)
        )
        blocks.append(Adf11Block(stage=stage, date=match.group(2).strip(), log10_coefficients=rows))
    for trailing in reader.remaining():
        stripped = trailing.strip()
        if stripped and not stripped.startswith("C") and not _is_delimiter_line(trailing):
            raise ValueError("ADF11: unexpected trailing content")
    return Adf11UnresolvedDataset(
        title=title,
        nuclear_charge=iz_max,
        density_count=id_max,
        temperature_count=it_max,
        stage_min=stage_min,
        stage_max=stage_max,
        log10_density_cm3=log_density,
        log10_temperature_eV=log_temperature,
        blocks=tuple(blocks),
    )


@dataclass(frozen=True)
class Adf04Level:
    index: int
    configuration: str
    multiplicity: int | None
    orbital_l: int | None
    coupling_raw: str
    excitation_energy_cm1: float


@dataclass(frozen=True)
class Adf04Transition:
    class_code: str
    upper_index: int
    lower_index: int
    einstein_a_s: float
    effective_collision_strengths: tuple[float, ...]
    bethe_limit: float | None


@dataclass(frozen=True)
class Adf04Dataset:
    symbol: str
    ion_charge: int
    nuclear_charge: int
    ion_charge_plus_one: int
    header_text: str
    levels: tuple[Adf04Level, ...]
    orbital_energies_ryd: tuple[float, ...]
    zeff: float
    control_text: str
    temperatures_K: tuple[float, ...]
    transitions: tuple[Adf04Transition, ...]
    format: Literal["adf04"] = "adf04"
    ityp: Literal[3] = 3
    temperature_unit: Literal["K"] = "K"
    effective_collision_strength_unit: Literal["1"] = "1"


_ADF04_TRANSITION_CLASSES = frozenset({" ", "1", "2", "3"})


def parse_adf04(text: str) -> Adf04Dataset:
    """Parse the basic ADF04 ITYP=3 fixed-column subset documented in appxa-04.

    Advanced parent lists/cards (STRG1/STRG2), ITYP!=3 and non-excitation
    transition classes are rejected explicitly. Trailing comment records
    (C lines), including any optional error block, are ignored and not parsed;
    comments inside the level/transition data sections are not supported.
    """

    lines = text.splitlines()
    index = 0
    while index < len(lines) and not lines[index].strip():
        index += 1
    if index >= len(lines):
        raise ValueError("ADF04: empty input")
    header = lines[index]
    if len(header) < 25:
        raise ValueError("ADF04: header line is shorter than fixed columns")
    symbol = header[0:3].strip()
    if not symbol:
        raise ValueError("ADF04: empty species symbol")
    try:
        ion_charge = int(header[3:5])
        nuclear_charge = int(header[5:15])
        ion_charge_plus_one = int(header[15:25])
    except ValueError as error:
        raise ValueError("ADF04: header charge columns must be integers") from error
    if nuclear_charge < 1 or not 0 <= ion_charge <= nuclear_charge:
        raise ValueError("ADF04: invalid ion/nuclear charge")
    header_text = header[25:].strip()
    if header_text:
        if _has_unsupported_parent_text(header_text):
            raise ValueError("ADF04: parent-list/advanced header text in STRG1 is not supported")
        _line_tokens(header_text, context="ADF04 header STRG1")
    index += 1
    levels: list[Adf04Level] = []
    level_indices: set[int] = set()
    orbital_energies: tuple[float, ...] = ()
    while True:
        if index >= len(lines):
            raise ValueError("ADF04: level list terminator -1 is missing")
        line = lines[index]
        index += 1
        stripped_line = line.strip()
        if stripped_line == "-1":
            level_index = -1
            orbital_tail = ""
        else:
            if len(line) < 5:
                raise ValueError("ADF04: truncated level record")
            try:
                level_index = int(line[0:5])
            except ValueError as error:
                raise ValueError("ADF04: level index must be an integer") from error
            orbital_tail = line[5:].strip()
        if level_index == -1:
            if orbital_tail:
                orbital_energies = tuple(
                    _fortran_float(token, context="ADF04 orbital energies")
                    for token in _line_tokens(orbital_tail, context="ADF04 orbital energies")
                )
            break
        if level_index <= 0 or level_index in level_indices:
            raise ValueError("ADF04: level indices must be positive and unique")
        if len(line) < 36:
            raise ValueError("ADF04: level record is shorter than fixed columns")
        configuration = line[6:24].strip()
        if not configuration:
            raise ValueError("ADF04: level configuration must not be empty")
        multiplicity_raw = line[25] if len(line) > 25 else ""
        il_raw = line[27] if len(line) > 27 else ""
        try:
            multiplicity = int(multiplicity_raw) if multiplicity_raw.strip() else None
            orbital_l = int(il_raw) if il_raw.strip() else None
        except ValueError as error:
            raise ValueError("ADF04: multiplicity/IL columns must be single integers") from error
        coupling_raw = line[28:36].strip()
        strg2 = line[36:].strip() if len(line) > 36 else ""
        if not strg2:
            raise ValueError("ADF04: level STRG2 must provide excitation energy")
        if _has_unsupported_parent_text(strg2):
            raise ValueError("ADF04: parent-card extensions in STRG2 are not supported")
        tokens = _line_tokens(strg2, context=f"ADF04 level {level_index} STRG2")
        if len(tokens) != 1:
            raise ValueError(
                "ADF04: STRG2 must contain exactly one excitation energy; "
                "parent-card or extra values are not supported"
            )
        excitation_energy = _fortran_float(tokens[0], context="ADF04 level energy")
        if excitation_energy < 0.0:
            raise ValueError("ADF04: excitation energy must be nonnegative")
        levels.append(Adf04Level(
            index=level_index,
            configuration=configuration,
            multiplicity=multiplicity,
            orbital_l=orbital_l,
            coupling_raw=coupling_raw,
            excitation_energy_cm1=excitation_energy,
        ))
        level_indices.add(level_index)
    if not levels:
        raise ValueError("ADF04: at least one level is required")
    if index >= len(lines):
        raise ValueError("ADF04: ZEFF/ITYP control line is missing")
    control = lines[index]
    index += 1
    if len(control) < 10:
        raise ValueError("ADF04: control line is shorter than fixed columns")
    zeff = _fortran_float(control[0:5].strip(), context="ADF04 ZEFF")
    try:
        ityp = int(control[5:10])
    except ValueError as error:
        raise ValueError("ADF04: ITYP must be an integer") from error
    if ityp != 3:
        raise ValueError(
            f"ADF04: ITYP={ityp} is not supported; only ITYP=3 effective collision strengths"
        )
    control_text = control[16:].strip()
    if index >= len(lines):
        raise ValueError("ADF04: temperature grid line is missing")
    temperature_tokens = _line_tokens(lines[index], context="ADF04 temperature grid")
    index += 1
    temperatures = tuple(
        _fortran_float(token, context="ADF04 temperature grid") for token in temperature_tokens
    )
    if not 1 <= len(temperatures) <= 14:
        raise ValueError("ADF04: temperature grid must contain 1..14 values")
    if any(value <= 0.0 for value in temperatures):
        raise ValueError("ADF04: temperatures must be positive")
    if len(temperatures) > 1:
        _strictly_increasing(temperatures, context="ADF04 temperature grid")
    by_index = {level.index: level for level in levels}
    transitions: list[Adf04Transition] = []
    while True:
        if index >= len(lines):
            raise ValueError("ADF04: transition terminator -1 -1 is missing")
        line = lines[index]
        index += 1
        stripped = line.strip()
        if re.fullmatch(r"-1(\s+-1)?", stripped):
            if re.fullmatch(r"-1", stripped):
                if index >= len(lines) or not re.fullmatch(r"-1\s+-1", lines[index].strip()):
                    raise ValueError("ADF04: first transition terminator must be followed by -1 -1")
                index += 1
            break
        if len(line) < 8:
            raise ValueError("ADF04: truncated transition record")
        class_code = line[0]
        if class_code not in _ADF04_TRANSITION_CLASSES:
            raise ValueError(f"ADF04: transition class {class_code!r} is not supported")
        try:
            upper_index = int(line[1:4])
            lower_index = int(line[4:8])
        except ValueError as error:
            raise ValueError("ADF04: transition indices must be integers") from error
        if upper_index not in by_index or lower_index not in by_index:
            raise ValueError("ADF04: transition references an unknown level")
        if upper_index == lower_index:
            raise ValueError("ADF04: transition must connect two distinct levels")
        upper_level = by_index[upper_index]
        lower_level = by_index[lower_index]
        if upper_level.excitation_energy_cm1 <= lower_level.excitation_energy_cm1:
            raise ValueError("ADF04: excitation transition requires an upper level above lower")
        strg5 = line[8:].strip()
        tokens = _line_tokens(strg5, context="ADF04 transition STRG5")
        expected = 1 + len(temperatures)
        if len(tokens) not in (expected, expected + 1):
            raise ValueError(
                "ADF04: transition STRG5 must contain A-value, one Upsilon per temperature "
                "and optional Bethe limit"
            )
        values = tuple(_fortran_float(token, context="ADF04 transition") for token in tokens)
        einstein_a = values[0]
        strengths = values[1:1 + len(temperatures)]
        bethe_limit = values[1 + len(temperatures)] if len(values) > expected else None
        if einstein_a < 0.0 or any(value < 0.0 for value in strengths):
            raise ValueError("ADF04: A-value and Upsilon values must be nonnegative")
        if bethe_limit is not None and bethe_limit < 0.0:
            raise ValueError("ADF04: Bethe high-energy limit must be nonnegative")
        if bethe_limit is not None and class_code not in (" ", "1", "2"):
            raise ValueError(
                "ADF04: Bethe high-energy limit is only valid for classes blank, 1 or 2"
            )
        transitions.append(Adf04Transition(
            class_code=class_code,
            upper_index=upper_index,
            lower_index=lower_index,
            einstein_a_s=einstein_a,
            effective_collision_strengths=strengths,
            bethe_limit=bethe_limit,
        ))
    if not transitions:
        raise ValueError("ADF04: at least one excitation transition is required")
    for trailing in lines[index:]:
        stripped = trailing.strip()
        if stripped and not stripped.startswith("C") and not _is_delimiter_line(trailing):
            raise ValueError("ADF04: unexpected trailing content")
    return Adf04Dataset(
        symbol=symbol,
        ion_charge=ion_charge,
        nuclear_charge=nuclear_charge,
        ion_charge_plus_one=ion_charge_plus_one,
        header_text=header_text,
        levels=tuple(levels),
        orbital_energies_ryd=orbital_energies,
        zeff=zeff,
        control_text=control_text,
        temperatures_K=temperatures,
        transitions=tuple(transitions),
    )


@dataclass(frozen=True)
class Adf04FixedLevel:
    """One level from the real ADF04 ITYP=3 fixed-column layout."""

    index: int
    raw_configuration: str
    configuration: str
    parent_term: str | None
    term: str
    multiplicity: int
    orbital_l: int
    j_value: float
    two_j: int
    degeneracy: int
    parity: str
    excitation_energy_cm1: float
    excitation_energy_eV: float


@dataclass(frozen=True)
class Adf04FixedTransition:
    """One transition from the real 4+4-index, 22x8-field ADF04 layout."""

    upper_index: int
    lower_index: int
    einstein_a_s: float
    effective_collision_strengths: tuple[float, ...]
    born_bethe_limit: float
    born_bethe_limit_raw: str


@dataclass(frozen=True)
class Adf04FixedDataset:
    """Parsed real-format ADF04 ITYP=3 dataset with signed Born/Bethe limit."""

    filename: str
    source_sha256: str
    header_raw: str
    symbol: str
    ion_charge: int
    nuclear_charge: int
    ion_charge_plus_one: int
    header_note: str
    ionisation_potential_cm1: float | None
    zeff: float
    ityp: int
    temperatures_K: tuple[float, ...]
    levels: tuple[Adf04FixedLevel, ...]
    transitions: tuple[Adf04FixedTransition, ...]
    trailing_comment_lines: int
    format: Literal["adf04_fixed_ityp3"] = "adf04_fixed_ityp3"
    temperature_unit: Literal["K"] = "K"
    effective_collision_strength_unit: Literal["1"] = "1"
    research_only: bool = True
    production_admission: bool = False


_L_INDEX_TO_LETTER_FIXED = "SPDFGHIK"
_LEVEL_COUPLING = re.compile(r"^\((\d+)\)\s*(\d+)\s*\(\s*([+-]?\d+(?:\.\d*)?)\s*\)$")
_PARENT_TERM = re.compile(r"\((\d+[SPDFGHIK]\*?)\)")
_FIXED_CONFIG_TOKEN = re.compile(r"(\d)([spdfg])(\d{0,2}?)(?=[.\s]*\d[spdfg]|[.\s]*$)")
_CM1_TO_EV = 1.239841984e-4


def _fixed_config_remove_parentheses(text: str) -> str:
    return re.sub(r"\([^)]*\)", "", text)


def fixed_configuration_key(configuration: str) -> str:
    """Canonical electron-configuration key ignoring parent/term parentheses."""
    return re.sub(r"[.\s]", "", _fixed_config_remove_parentheses(configuration))


def fixed_configuration_parity(configuration: str) -> Literal["even", "odd"]:
    "Parity from electron-configuration orbitals only (parent term parentheses ignored)."
    stripped = _fixed_config_remove_parentheses(configuration)
    total = 0
    for match in _FIXED_CONFIG_TOKEN.finditer(stripped):
        total += "spdfg".index(match.group(2)) * int(match.group(3) or "1")
    return "odd" if total % 2 else "even"


def _fixed_j_text(j_value: float) -> str:
    two_j = int(round(2.0 * j_value))
    return f"{two_j}/2"


def parse_adf04_fixed_ityp3(
    text: str, *, filename: str, source_sha256: str,
) -> Adf04FixedDataset:
    """Parse the real fixed-column ADF04 ITYP=3 collision-strength layout.

    The format is the one used by the author-authorized McElroy 2024 Ar II
    dataset:

    * header: symbol / charge / nuclear charge / charge+1 and optional IonP(term)
      note; parenthetical header note is preserved rather than rejected;
    * levels: fixed columns ``index[0:5]``, configuration ``[6:24]``,
      ``(2S+1)L(2J)`` coupling ``[24:36]`` and excitation energy ``[36:]`` in
      cm-1;
    * control: ZEFF ``[0:5]``, ITYP ``[5:10]`` and Fortran temperature grid K;
    * transitions: first 8 characters are two 4-character level indices, followed
      by exactly 22 8-character fields: A-value, 20 Maxwellian Upsilon values and
      one signed Born/Bethe high-energy limit. Fields are sliced at fixed widths;
      whitespace splitting that could glue a leading minus sign or turn the
      limit into a 21st temperature is forbidden.

    The Born/Bethe limit sign is preserved verbatim. Neither Upsilon nor the
    limit is interpreted as a cross section.
    """

    lines = text.splitlines()
    index = 0
    while index < len(lines) and not lines[index].strip():
        index += 1
    if index >= len(lines):
        raise ValueError("ADF04 fixed: empty input")
    header = lines[index]
    index += 1
    if len(header) < 25:
        raise ValueError("ADF04 fixed: header shorter than fixed columns")
    symbol = header[0:3].strip()
    if not symbol:
        raise ValueError("ADF04 fixed: empty species symbol")
    try:
        ion_charge = int(header[3:5])
        nuclear_charge = int(header[5:15])
        ion_charge_plus_one = int(header[15:25])
    except ValueError as error:
        raise ValueError("ADF04 fixed: invalid header charge columns") from error
    if nuclear_charge < 1 or not 0 <= ion_charge <= nuclear_charge:
        raise ValueError("ADF04 fixed: invalid ion/nuclear charge")
    header_note = header[25:].strip()
    ionisation_potential_cm1: float | None = None
    if header_note:
        head_potential = re.match(r"^([+-]?(?:\d+\.\d*|\.\d+|\d+))", header_note)
        if head_potential is not None:
            ionisation_potential_cm1 = _fortran_float(
                head_potential.group(1), context="ADF04 fixed header IonP",
            )
            if ionisation_potential_cm1 <= 0.0:
                raise ValueError("ADF04 fixed: ionisation potential must be positive")

    levels: list[Adf04FixedLevel] = []
    seen_indices: set[int] = set()
    terminated = False
    while index < len(lines):
        line = lines[index]
        index += 1
        if not line.strip():
            continue
        if re.fullmatch(r"-1", line.strip()):
            terminated = True
            break
        if len(line) < 36:
            raise ValueError("ADF04 fixed: truncated level record")
        try:
            level_index = int(line[0:5])
        except ValueError as error:
            raise ValueError("ADF04 fixed: invalid level index") from error
        if level_index <= 0 or level_index in seen_indices:
            raise ValueError("ADF04 fixed: duplicate/invalid level index")
        configuration = line[6:24].strip()
        if not configuration:
            raise ValueError("ADF04 fixed: empty level configuration")
        coupling_text = line[24:36].strip()
        coupling = _LEVEL_COUPLING.fullmatch(coupling_text)
        if coupling is None:
            raise ValueError(
                f"ADF04 fixed: unsupported level coupling for {level_index}: {coupling_text!r}"
            )
        multiplicity = int(coupling.group(1))
        orbital_l = int(coupling.group(2))
        j_value = float(coupling.group(3))
        if multiplicity <= 0 or not 0 <= orbital_l < len(_L_INDEX_TO_LETTER_FIXED):
            raise ValueError(f"ADF04 fixed: invalid multiplicity/L for level {level_index}")
        if not isfinite(j_value) or j_value < 0.0:
            raise ValueError(f"ADF04 fixed: invalid J for level {level_index}")
        two_j_value = 2.0 * j_value
        two_j = int(round(two_j_value))
        if abs(two_j_value - two_j) > 1e-9 or two_j < 0:
            raise ValueError(f"ADF04 fixed: J must be integer/half-integer for level {level_index}")
        degeneracy = two_j + 1
        rest = line[36:].strip()
        if not rest:
            raise ValueError(f"ADF04 fixed: missing excitation energy for level {level_index}")
        energy_tokens = rest.split()
        if len(energy_tokens) != 1:
            raise ValueError(
                f"ADF04 fixed: unexpected energy tail for level {level_index}: {rest!r}"
            )
        energy_cm1 = _fortran_float(
            energy_tokens[0], context=f"ADF04 fixed level {level_index} energy"
        )
        if energy_cm1 < 0.0:
            raise ValueError("ADF04 fixed: negative excitation energy")
        term = f"{multiplicity}{_L_INDEX_TO_LETTER_FIXED[orbital_l]}"
        parent = _PARENT_TERM.search(configuration)
        levels.append(Adf04FixedLevel(
            index=level_index,
            raw_configuration=configuration,
            configuration=configuration,
            parent_term=parent.group(1) if parent else None,
            term=term,
            multiplicity=multiplicity,
            orbital_l=orbital_l,
            j_value=float(j_value),
            two_j=two_j,
            degeneracy=degeneracy,
            parity=fixed_configuration_parity(configuration),
            excitation_energy_cm1=energy_cm1,
            excitation_energy_eV=energy_cm1 * _CM1_TO_EV,
        ))
        seen_indices.add(level_index)
    if not terminated:
        raise ValueError("ADF04 fixed: level terminator -1 missing")
    if not levels or seen_indices != set(range(1, len(levels) + 1)):
        raise ValueError("ADF04 fixed: levels must be contiguous 1..N")
    if index >= len(lines):
        raise ValueError("ADF04 fixed: control line missing")
    control = lines[index]
    index += 1
    if len(control) < 10:
        raise ValueError("ADF04 fixed: control line shorter than fixed columns")
    zeff = _fortran_float(control[0:5].strip(), context="ADF04 fixed ZEFF")
    try:
        ityp = int(control[5:10])
    except ValueError as error:
        raise ValueError("ADF04 fixed: invalid ITYP") from error
    if ityp != 3:
        raise ValueError(f"ADF04 fixed: ITYP={ityp} unsupported; only ITYP=3")
    grid_text = control[10:].strip()
    if not grid_text:
        if index >= len(lines):
            raise ValueError("ADF04 fixed: temperature grid missing")
        grid_text = lines[index].strip()
        index += 1
    temperature_tokens = _line_tokens(grid_text, context="ADF04 fixed temperature grid")
    temperatures_K = tuple(
        _fortran_float(token, context="ADF04 fixed temperature grid")
        for token in temperature_tokens
    )
    if not 1 <= len(temperatures_K) <= 64:
        raise ValueError("ADF04 fixed: temperature grid must contain 1..64 values")
    if any(value <= 0.0 for value in temperatures_K):
        raise ValueError("ADF04 fixed: temperatures must be positive")
    if len(temperatures_K) > 1:
        _strictly_increasing(temperatures_K, context="ADF04 fixed temperature grid")

    transitions: list[Adf04FixedTransition] = []
    seen_pairs: set[tuple[int, int]] = set()
    terminated_transitions = False
    expected_fields = 2 + len(temperatures_K)
    expected_line_length = 8 + expected_fields * 8
    while index < len(lines):
        line = lines[index]
        index += 1
        stripped = line.strip()
        if not stripped:
            continue
        if re.fullmatch(r"-1", stripped):
            while index < len(lines) and not lines[index].strip():
                index += 1
            if index >= len(lines) or re.fullmatch(r"-1\s+-1", lines[index].strip()) is None:
                raise ValueError("ADF04 fixed: missing -1 -1 transition terminator")
            index += 1
            terminated_transitions = True
            break
        if re.fullmatch(r"-1\s+-1", stripped):
            terminated_transitions = True
            break
        if stripped.lower().startswith("c"):
            continue
        if len(line) < expected_line_length:
            raise ValueError(
                f"ADF04 fixed: transition line shorter than fixed 184 columns ({len(line)})"
            )
        if line[expected_line_length:].strip():
            raise ValueError(
                "ADF04 fixed: unexpected trailing transition text after fixed 184 columns"
            )
        upper_field, lower_field = line[0:4], line[4:8]
        if not upper_field.strip() or not lower_field.strip():
            raise ValueError("ADF04 fixed: blank transition index field")
        try:
            upper_index = int(upper_field.strip())
            lower_index = int(lower_field.strip())
        except ValueError as error:
            raise ValueError("ADF04 fixed: invalid transition indices") from error
        if upper_index not in seen_indices or lower_index not in seen_indices:
            raise ValueError("ADF04 fixed: transition references an unknown level")
        if upper_index <= lower_index:
            raise ValueError("ADF04 fixed: transition requires upper index > lower index")
        pair = (upper_index, lower_index)
        if pair in seen_pairs:
            raise ValueError("ADF04 fixed: duplicate transition pair")
        values: list[float] = []
        raw_fields: list[str] = []
        for field_index in range(expected_fields):
            field = line[8 + 8 * field_index:16 + 8 * field_index]
            if not field.strip():
                raise ValueError(
                    f"ADF04 fixed: empty fixed field {field_index} "
                    f"in transition {upper_index}-{lower_index}"
                )
            raw_fields.append(field.strip())
            values.append(_fortran_float(field, context="ADF04 fixed transition field"))
        einstein_a = values[0]
        strengths = tuple(values[1: 1 + len(temperatures_K)])
        bethe_limit = values[-1]
        if einstein_a < 0.0 or any(value < 0.0 for value in strengths):
            raise ValueError("ADF04 fixed: negative A-value or Upsilon")
        if any(not isfinite(value) for value in values):
            raise ValueError("ADF04 fixed: non-finite transition value")
        transitions.append(Adf04FixedTransition(
            upper_index=upper_index,
            lower_index=lower_index,
            einstein_a_s=einstein_a,
            effective_collision_strengths=strengths,
            born_bethe_limit=bethe_limit,
            born_bethe_limit_raw=raw_fields[-1],
        ))
        seen_pairs.add(pair)
    if not terminated_transitions:
        raise ValueError("ADF04 fixed: transition terminator -1 -1 missing")
    if not transitions:
        raise ValueError("ADF04 fixed: at least one transition is required")
    trailing_comments = sum(1 for line in lines[index:] if line.strip().lower().startswith("c"))
    for trailing in lines[index:]:
        stripped_trailing = trailing.strip()
        if (
            stripped_trailing
            and not stripped_trailing.lower().startswith("c")
            and not _is_delimiter_line(trailing)
        ):
            raise ValueError("ADF04 fixed: unexpected trailing content")
    return Adf04FixedDataset(
        filename=filename,
        source_sha256=source_sha256,
        header_raw=header,
        symbol=symbol,
        ion_charge=ion_charge,
        nuclear_charge=nuclear_charge,
        ion_charge_plus_one=ion_charge_plus_one,
        header_note=header_note,
        ionisation_potential_cm1=ionisation_potential_cm1,
        zeff=zeff,
        ityp=ityp,
        temperatures_K=temperatures_K,
        levels=tuple(levels),
        transitions=tuple(transitions),
        trailing_comment_lines=trailing_comments,
    )
