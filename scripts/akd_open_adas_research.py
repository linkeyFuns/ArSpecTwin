# ruff: noqa: E501
"""Research-only adapters for local OPEN-ADAS ADF04/ADF11 format audits.

These parsers do not build production atomic snapshots, do not produce
production rates and do not decompose effective ADF11 coefficients into
state-resolved rates. They exist to audit the locally downloaded OPEN-ADAS
files and their Ar II state-mapping candidates.
"""

from __future__ import annotations

import csv
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CM1_TO_EV = 1.239841984e-4
KELVIN_TO_EV = 8.617333262e-5
L_INDEX_TO_LETTER = "SPDFGHIK"
_LS_TERM = re.compile(r"^(\d+)([SPDFGHIK])(\*?)$")
_CONFIG_TOKEN = re.compile(
    r"(\d)([spdfg])(\d{0,2}?)(?=[.\s]*\d[spdfg]|[.\s]*$)"
)
_PARENT_TERM = re.compile(r"\((\d+[SPDFGHIK]\*?)\)")


def fortran_float(token: str) -> float:
    text = token.strip().replace("D", "E").replace("d", "e")
    if "E" not in text and re.fullmatch(r"[+-]?[\d.]+[+-]\d+", text):
        split_at = max(text.rfind("+"), text.rfind("-"))
        if split_at > 0:
            text = f"{text[:split_at]}E{text[split_at:]}"
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"non-finite numeric value: {token!r}")
    return value


def configuration_tokens(configuration: str) -> tuple[tuple[str, str, int], ...]:
    stripped = re.sub(r"\([^)]*\)", "", configuration)
    tokens: list[tuple[str, str, int]] = []
    for match in _CONFIG_TOKEN.finditer(stripped):
        tokens.append((match.group(1), match.group(2), int(match.group(3) or "1")))
    return tuple(tokens)


def configuration_key(configuration: str) -> str:
    tokens = configuration_tokens(configuration)
    if tokens and tokens[0] == ("3", "s", 2):
        tokens = tokens[1:]
    return "".join(
        f"{principal}{orbital}{occupancy if occupancy != 1 else ''}"
        for principal, orbital, occupancy in tokens
    )


def configuration_parity(configuration: str) -> str:
    total = sum(
        occupancy * "spdfg".index(orbital)
        for _principal, orbital, occupancy in configuration_tokens(configuration)
    )
    return "odd" if total % 2 else "even"


def parent_terms(configuration: str) -> tuple[str, ...]:
    return tuple(_PARENT_TERM.findall(configuration))


def parse_ls_term(term: str) -> tuple[int, int, str] | None:
    match = _LS_TERM.fullmatch(term.strip())
    if match is None:
        return None
    return (
        int(match.group(1)),
        L_INDEX_TO_LETTER.index(match.group(2)),
        "odd" if match.group(3) == "*" else "even",
    )


def parse_j(j_value: str) -> float:
    text = j_value.strip()
    if "/" in text:
        numerator, denominator = text.split("/", 1)
        return float(numerator) / float(denominator)
    return float(text)


@dataclass(frozen=True)
class Adf04ResearchLevel:
    index: int
    raw_state: str
    configuration: str
    term_text: str | None
    multiplicity: int
    orbital_l: int
    last_coupling_value: float
    excitation_energy_cm1: float
    excitation_energy_eV: float
    parity: str
    configuration_key: str


@dataclass(frozen=True)
class Adf04ResearchTransition:
    upper_index: int
    lower_index: int
    einstein_a_s: float
    effective_collision_strengths: tuple[float, ...]
    bethe_limit: float | None


@dataclass(frozen=True)
class Adf04ResearchDataset:
    filename: str
    source_sha256: str
    header_raw: str
    symbol: str
    ion_charge: int
    nuclear_charge: int
    ion_charge_plus_one: int
    header_note: str
    zeff: float
    ityp: int
    temperatures_K: tuple[float, ...]
    levels: tuple[Adf04ResearchLevel, ...]
    transitions: tuple[Adf04ResearchTransition, ...]
    trailing_comment_lines: int
    research_only: bool = True
    production_admission: bool = False


def parse_adf04_research(
    text: str, *, filename: str, source_sha256: str,
) -> Adf04ResearchDataset:
    lines = text.splitlines()
    cursor = 0
    while cursor < len(lines) and not lines[cursor].strip():
        cursor += 1
    if cursor >= len(lines):
        raise ValueError("ADF04 research parser: empty input")
    header = lines[cursor]
    cursor += 1
    if len(header) < 25:
        raise ValueError("ADF04 research parser: header shorter than fixed columns")
    symbol = header[0:3].strip()
    try:
        ion_charge = int(header[3:5])
        nuclear_charge = int(header[5:15])
        ion_charge_plus_one = int(header[15:25])
    except ValueError as error:
        raise ValueError("ADF04 research parser: invalid header charges") from error
    if not symbol or nuclear_charge < 1 or not 0 <= ion_charge <= nuclear_charge:
        raise ValueError("ADF04 research parser: invalid header identity")
    header_note = header[25:].strip()

    levels: list[Adf04ResearchLevel] = []
    seen_indices: set[int] = set()
    while cursor < len(lines):
        line = lines[cursor]
        cursor += 1
        if line.strip() == "-1":
            break
        if len(line) < 5:
            raise ValueError("ADF04 research parser: truncated level line")
        try:
            level_index = int(line[:5])
        except ValueError as error:
            raise ValueError("ADF04 research parser: invalid level index") from error
        if level_index <= 0 or level_index in seen_indices:
            raise ValueError("ADF04 research parser: duplicate/invalid level index")
        left = line.split("{", 1)[0].rstrip()
        if len(left) <= 5:
            raise ValueError("ADF04 research parser: level missing state/energy")
        body, energy_text = left[5:].rstrip().rsplit(None, 1)
        coupling = re.search(
            r"\((\d+)\)\s*(\d)\s*\(\s*([-0-9.]+)\s*\)\s*$", body,
        )
        if coupling is None:
            raise ValueError(f"ADF04 research parser: unsupported level {level_index}")
        raw_state = body[:coupling.start()].strip()
        if not raw_state:
            raise ValueError("ADF04 research parser: empty level state text")
        energy_cm1 = fortran_float(energy_text)
        if energy_cm1 < 0.0:
            raise ValueError("ADF04 research parser: negative excitation energy")
        term_match = re.search(r"\((\d+[SPDFGHIK])\*?\)$", raw_state)
        term_text = term_match.group(1) if term_match else None
        levels.append(
            Adf04ResearchLevel(
                index=level_index,
                raw_state=raw_state,
                configuration=raw_state,
                term_text=term_text,
                multiplicity=int(coupling.group(1)),
                orbital_l=int(coupling.group(2)),
                last_coupling_value=float(coupling.group(3)),
                excitation_energy_cm1=energy_cm1,
                excitation_energy_eV=energy_cm1 * CM1_TO_EV,
                parity=configuration_parity(raw_state),
                configuration_key=configuration_key(raw_state),
            )
        )
        seen_indices.add(level_index)
    else:
        raise ValueError("ADF04 research parser: level terminator -1 missing")
    if not levels or seen_indices != set(range(1, len(levels) + 1)):
        raise ValueError("ADF04 research parser: levels must be 1..N contiguous")
    if cursor >= len(lines):
        raise ValueError("ADF04 research parser: control line missing")
    control = lines[cursor]
    cursor += 1
    if len(control) < 10:
        raise ValueError("ADF04 research parser: control line shorter than 10 columns")
    zeff = fortran_float(control[0:5])
    try:
        ityp = int(control[5:10])
    except ValueError as error:
        raise ValueError("ADF04 research parser: invalid ITYP") from error
    if ityp != 3:
        raise ValueError(f"ADF04 research parser: ITYP={ityp} unsupported")
    grid_text = control[16:].strip()
    if not grid_text:
        if cursor >= len(lines):
            raise ValueError("ADF04 research parser: temperature grid missing")
        grid_text = lines[cursor].strip()
        cursor += 1
    temperatures_K = tuple(
        fortran_float(token) for token in grid_text.split()
    )
    if not temperatures_K or any(value <= 0.0 for value in temperatures_K):
        raise ValueError("ADF04 research parser: invalid temperature grid")
    if any(b <= a for a, b in zip(temperatures_K, temperatures_K[1:], strict=False)):
        raise ValueError("ADF04 research parser: temperature grid not increasing")

    transitions: list[Adf04ResearchTransition] = []
    seen_pairs: set[tuple[int, int]] = set()
    terminated = False
    while cursor < len(lines):
        line = lines[cursor]
        cursor += 1
        stripped = line.strip()
        if not stripped:
            continue
        if re.fullmatch(r"-1(?:\s+-1)?", stripped):
            terminated = True
            if stripped == "-1":
                while cursor < len(lines) and not lines[cursor].strip():
                    cursor += 1
                if cursor >= len(lines) or re.fullmatch(
                    r"-1\s+-1", lines[cursor].strip(),
                ) is None:
                    raise ValueError("ADF04 research parser: missing -1 -1 terminator")
                cursor += 1
            break
        if stripped[0] in ("C", "c"):
            continue
        tokens = stripped.split()
        expected_values = 1 + len(temperatures_K)
        if len(tokens) not in (2 + expected_values, 2 + expected_values + 1):
            raise ValueError(
                "ADF04 research parser: transition STRG5 length does not match "
                "A-value + one value per temperature (+ optional Bethe limit)"
            )
        try:
            upper_index = int(tokens[0])
            lower_index = int(tokens[1])
        except ValueError as error:
            raise ValueError("ADF04 research parser: invalid transition indices") from error
        if upper_index not in seen_indices or lower_index not in seen_indices:
            raise ValueError("ADF04 research parser: transition references unknown level")
        if upper_index <= lower_index:
            raise ValueError("ADF04 research parser: transition requires upper > lower")
        pair = (upper_index, lower_index)
        if pair in seen_pairs:
            raise ValueError("ADF04 research parser: duplicate transition pair")
        values = tuple(fortran_float(token) for token in tokens[2:])
        einstein_a = values[0]
        strengths = values[1:1 + len(temperatures_K)]
        bethe_limit = values[1 + len(temperatures_K)] if len(values) > expected_values else None
        if einstein_a < 0.0 or any(value < 0.0 for value in strengths):
            raise ValueError("ADF04 research parser: negative A or collision strength")
        if bethe_limit is not None and bethe_limit < 0.0:
            raise ValueError("ADF04 research parser: negative Bethe limit")
        transitions.append(
            Adf04ResearchTransition(
                upper_index=upper_index,
                lower_index=lower_index,
                einstein_a_s=einstein_a,
                effective_collision_strengths=strengths,
                bethe_limit=bethe_limit,
            )
        )
        seen_pairs.add(pair)
    if not terminated:
        raise ValueError("ADF04 research parser: transition terminator missing")
    trailing_comments = sum(
        1 for line in lines[cursor:] if line.strip().lower().startswith("c")
    )
    return Adf04ResearchDataset(
        filename=filename,
        source_sha256=source_sha256,
        header_raw=header,
        symbol=symbol,
        ion_charge=ion_charge,
        nuclear_charge=nuclear_charge,
        ion_charge_plus_one=ion_charge_plus_one,
        header_note=header_note,
        zeff=zeff,
        ityp=ityp,
        temperatures_K=temperatures_K,
        levels=tuple(levels),
        transitions=tuple(transitions),
        trailing_comment_lines=trailing_comments,
    )


@dataclass(frozen=True)
class Adf11ResearchBlock:
    stage: int
    date: str
    kind: str
    iprt: int
    igrd: int
    log10_coefficients: tuple[tuple[float, ...], ...]


@dataclass(frozen=True)
class Adf11ResearchDataset:
    filename: str
    source_sha256: str
    title: str
    iz_max: int
    density_count: int
    temperature_count: int
    stage_min: int
    stage_max: int
    log10_density_cm3: tuple[float, ...]
    log10_temperature_eV: tuple[float, ...]
    blocks: tuple[Adf11ResearchBlock, ...]
    research_only: bool = True
    effective_coefficient_only: bool = True
    state_resolved_decomposition_allowed: bool = False
    production_admission: bool = False


def _is_dash_only(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and set(stripped) <= {"-"}


def parse_adf11_research(
    text: str, *, filename: str, source_sha256: str,
) -> Adf11ResearchDataset:
    lines = text.splitlines()
    cursor = 0
    while cursor < len(lines) and not lines[cursor].strip():
        cursor += 1
    if cursor >= len(lines):
        raise ValueError("ADF11 research parser: empty input")
    header = lines[cursor]
    cursor += 1
    if "/" not in header:
        raise ValueError("ADF11 research parser: header missing title separator")
    dimensions_text, _, title_raw = header.partition("/")
    parts = dimensions_text.split()
    if len(parts) != 5:
        raise ValueError("ADF11 research parser: header needs five integer dimensions")
    try:
        iz_max, id_max, it_max, stage_min, stage_max = (int(part) for part in parts)
    except ValueError as error:
        raise ValueError("ADF11 research parser: non-integer dimensions") from error
    if (
        iz_max < 1
        or id_max < 2
        or it_max < 2
        or stage_min != 1
        or stage_max != iz_max
    ):
        raise ValueError("ADF11 research parser: unsupported dimensions")
    title = title_raw.strip().strip("/").strip()
    if not title:
        raise ValueError("ADF11 research parser: empty title")

    prefix_values: list[float] = []
    while cursor < len(lines):
        line = lines[cursor]
        if "/ Z1=" in line:
            break
        if "/Z1=" in line:
            break
        stripped = line.strip()
        if not stripped or _is_dash_only(line):
            cursor += 1
            continue
        if stripped.lower().startswith("c"):
            cursor += 1
            continue
        prefix_values.extend(fortran_float(token) for token in stripped.split())
        cursor += 1
    expected_prefix = id_max + it_max
    if len(prefix_values) != expected_prefix:
        raise ValueError(
            f"ADF11 research parser: prefix values {len(prefix_values)} != {expected_prefix}"
        )
    log_density = tuple(prefix_values[:id_max])
    log_temperature = tuple(prefix_values[id_max:])
    if any(b <= a for a, b in zip(log_density, log_density[1:], strict=False)):
        raise ValueError("ADF11 research parser: log density grid not increasing")
    if any(
        b <= a for a, b in zip(log_temperature, log_temperature[1:], strict=False)
    ):
        raise ValueError("ADF11 research parser: log temperature grid not increasing")

    blocks: list[Adf11ResearchBlock] = []
    while cursor < len(lines):
        line = lines[cursor]
        if "/ Z1=" not in line and "/Z1=" not in line:
            stripped = line.strip()
            if stripped and not stripped.lower().startswith("c") and not _is_dash_only(line):
                raise ValueError("ADF11 research parser: unexpected content between blocks")
            cursor += 1
            continue
        stage_match = re.search(r"Z1\s*=\s*(\d+)", line)
        if stage_match is None:
            raise ValueError("ADF11 research parser: block header missing Z1")
        stage = int(stage_match.group(1))
        date_match = re.search(r"DATE\s*=\s*([^/]+)", line)
        date_text = date_match.group(1).strip() if date_match else ""
        iprt_match = re.search(r"IPRT\s*=\s*(\d+)", line)
        igrd_match = re.search(r"IGRD\s*=\s*(\d+)", line)
        iprt = int(iprt_match.group(1)) if iprt_match else 0
        igrd = int(igrd_match.group(1)) if igrd_match else 0
        kind_match = re.search(r"IGRD\s*=\s*\d+\s*/\s*([A-Za-z]+)", line)
        kind = kind_match.group(1).strip() if kind_match else ""
        cursor += 1
        values: list[float] = []
        while cursor < len(lines):
            candidate = lines[cursor]
            if "/ Z1=" in candidate or "/Z1=" in candidate:
                break
            stripped = candidate.strip()
            if not stripped or _is_dash_only(candidate):
                cursor += 1
                continue
            if stripped.lower().startswith("c"):
                cursor += 1
                continue
            values.extend(fortran_float(token) for token in stripped.split())
            cursor += 1
        expected_values = it_max * id_max
        if len(values) != expected_values:
            raise ValueError(
                f"ADF11 research parser: block Z1={stage} has {len(values)} values; "
                f"expected {expected_values}"
            )
        rows = tuple(
            tuple(values[row * id_max:(row + 1) * id_max])
            for row in range(it_max)
        )
        blocks.append(
            Adf11ResearchBlock(
                stage=stage,
                date=date_text,
                kind=kind,
                iprt=iprt,
                igrd=igrd,
                log10_coefficients=rows,
            )
        )
    if [block.stage for block in blocks] != list(range(stage_min, stage_max + 1)):
        raise ValueError("ADF11 research parser: blocks are not complete 1..IZMAX")
    return Adf11ResearchDataset(
        filename=filename,
        source_sha256=source_sha256,
        title=title,
        iz_max=iz_max,
        density_count=id_max,
        temperature_count=it_max,
        stage_min=stage_min,
        stage_max=stage_max,
        log10_density_cm3=log_density,
        log10_temperature_eV=log_temperature,
        blocks=tuple(blocks),
    )


def load_nist_ar_ii_states(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    raw_rows = 0
    unique: dict[tuple[str, str, str, float], float] = {}
    with path.open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            raw_rows += 1
            for side in ("i", "k"):
                configuration = row.get(f"conf_{side}", "").strip()
                term = row.get(f"term_{side}", "").strip()
                j_value = row.get(f"J_{side}", "").strip()
                energy_text = row.get(f"E{side}(eV)", "").strip()
                if not (configuration and term and j_value and energy_text):
                    continue
                energy = float(energy_text)
                unique[(configuration, term, j_value, round(energy, 6))] = energy
    states: list[dict[str, Any]] = []
    unparseable_terms: Counter[str] = Counter()
    for (configuration, term, j_value, _rounded), energy in sorted(
        unique.items(), key=lambda item: (item[1], item[0]),
    ):
        parsed_term = parse_ls_term(term)
        j = parse_j(j_value)
        state: dict[str, Any] = {
            "conf": configuration,
            "term": term,
            "j_text": j_value,
            "j": j,
            "energy_eV": energy,
            "configuration_key": configuration_key(configuration),
            "parity": configuration_parity(configuration),
            "parent_terms": parent_terms(configuration),
            "term_parseable": parsed_term is not None,
        }
        if parsed_term is None:
            unparseable_terms[term] += 1
        else:
            multiplicity, orbital_l, term_parity = parsed_term
            state["multiplicity"] = multiplicity
            state["orbital_l"] = orbital_l
            state["term_parity"] = term_parity
        states.append(state)
    info = {
        "source_rows": raw_rows,
        "unique_state_entries": len(states),
        "term_parseable_states": sum(1 for state in states if state["term_parseable"]),
        "term_unparseable_states": sum(
            1 for state in states if not state["term_parseable"]
        ),
        "term_unparseable_examples": [
            {"term": term, "state_count": count}
            for term, count in unparseable_terms.most_common(8)
        ],
    }
    return states, info


def map_cllike_terms_to_nist(
    dataset: Adf04ResearchDataset, nist_states: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    term_groups: dict[tuple[Any, ...], list[float]] = defaultdict(list)
    for state in nist_states:
        if not state["term_parseable"]:
            continue
        key = (
            state["configuration_key"],
            state["multiplicity"],
            state["orbital_l"],
            state["term_parity"],
            state["parent_terms"],
        )
        term_groups[key].append(state["energy_eV"])
    rows: list[dict[str, Any]] = []
    diffs: list[float] = []
    for level in dataset.levels:
        match = re.search(r"\((\d+[SPDFGHIK])\*?\)$", level.raw_state)
        config_text = level.raw_state[:match.start()] if match else level.raw_state
        parents = parent_terms(config_text)
        key = (
            level.configuration_key,
            level.multiplicity,
            level.orbital_l,
            level.parity,
            parents,
        )
        energies = term_groups.get(key, [])
        if energies:
            centroid = sum(energies) / len(energies)
            diff = abs(centroid - level.excitation_energy_eV)
            diffs.append(diff)
            rows.append(
                {
                    "level_index": level.index,
                    "raw_state": level.raw_state,
                    "configuration_key": level.configuration_key,
                    "parity": level.parity,
                    "multiplicity": level.multiplicity,
                    "orbital_l": level.orbital_l,
                    "excitation_energy_eV": level.excitation_energy_eV,
                    "nist_multiplet_level_count": len(energies),
                    "nist_multiplet_min_eV": min(energies),
                    "nist_multiplet_max_eV": max(energies),
                    "nist_multiplet_centroid_eV": centroid,
                    "abs_diff_centroid_eV": diff,
                    "mapping_status": "nist_multiplet_group_candidate",
                    "note": "term-resolved; no unique J mapping",
                }
            )
        else:
            rows.append(
                {
                    "level_index": level.index,
                    "raw_state": level.raw_state,
                    "configuration_key": level.configuration_key,
                    "parity": level.parity,
                    "multiplicity": level.multiplicity,
                    "orbital_l": level.orbital_l,
                    "excitation_energy_eV": level.excitation_energy_eV,
                    "nist_multiplet_level_count": 0,
                    "nist_multiplet_min_eV": "",
                    "nist_multiplet_max_eV": "",
                    "nist_multiplet_centroid_eV": "",
                    "abs_diff_centroid_eV": "",
                    "mapping_status": "no_nist_multiplet_candidate",
                    "note": "term-resolved; no unique J mapping",
                }
            )
    diffs_sorted = sorted(diffs)
    summary = {
        "adf04_levels": len(dataset.levels),
        "mapped_multiplet_groups": len(diffs),
        "unmatched_multiplet_groups": len(dataset.levels) - len(diffs),
        "median_abs_diff_centroid_eV": (
            diffs_sorted[len(diffs_sorted) // 2] if diffs_sorted else None
        ),
        "max_abs_diff_centroid_eV": max(diffs_sorted) if diffs_sorted else None,
        "within_0.05_eV": sum(1 for value in diffs if value <= 0.05),
        "within_0.2_eV": sum(1 for value in diffs if value <= 0.2),
        "mapping_scope": (
            "NIST multiplet centroids filtered by configuration/parent/term; "
            "not a J-resolved state mapping"
        ),
    }
    return rows, summary


def map_ssh42_levels_to_nist(
    dataset: Adf04ResearchDataset, nist_states: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    identities = Counter(
        (
            level.configuration_key,
            level.multiplicity,
            level.orbital_l,
            level.parity,
            level.last_coupling_value,
        )
        for level in dataset.levels
    )
    nist_index: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for state in nist_states:
        if not state["term_parseable"]:
            continue
        key = (
            state["configuration_key"],
            state["multiplicity"],
            state["orbital_l"],
            state["term_parity"],
            state["j"],
        )
        nist_index[key].append(state)
    rows: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    diffs: list[float] = []
    unique_both_diffs: list[float] = []
    for level in dataset.levels:
        identity = (
            level.configuration_key,
            level.multiplicity,
            level.orbital_l,
            level.parity,
            level.last_coupling_value,
        )
        occurrences = identities[identity]
        candidates = nist_index.get(identity, [])
        base = {
            "level_index": level.index,
            "raw_state": level.raw_state,
            "configuration_key": level.configuration_key,
            "parity": level.parity,
            "multiplicity": level.multiplicity,
            "orbital_l": level.orbital_l,
            "j": level.last_coupling_value,
            "excitation_energy_eV": level.excitation_energy_eV,
            "adf_identity_occurrences": occurrences,
            "nist_candidate_count": len(candidates),
        }
        if not candidates:
            counts["no_nist_identity"] += 1
            base.update(
                {
                    "match_class": "no_nist_identity",
                    "best_nist_conf": "",
                    "best_nist_term": "",
                    "best_nist_j": "",
                    "best_nist_energy_eV": "",
                    "abs_energy_diff_eV": "",
                }
            )
            rows.append(base)
            continue
        best = min(candidates, key=lambda item: abs(item["energy_eV"] - level.excitation_energy_eV))
        diff = abs(best["energy_eV"] - level.excitation_energy_eV)
        diffs.append(diff)
        if occurrences == 1 and len(candidates) == 1:
            match_class = "unique_both"
            unique_both_diffs.append(diff)
            if diff <= 0.05:
                counts["unique_both_within_0.05_eV"] += 1
            if diff <= 0.2:
                counts["unique_both_within_0.2_eV"] += 1
        elif occurrences > 1 and len(candidates) == 1:
            match_class = "duplicate_adf_identity"
        elif occurrences == 1 and len(candidates) > 1:
            match_class = "multiple_nist_identity"
        else:
            match_class = "duplicate_adf_and_multiple_nist"
        counts[match_class] += 1
        base.update(
            {
                "match_class": match_class,
                "best_nist_conf": best["conf"],
                "best_nist_term": best["term"],
                "best_nist_j": best["j_text"],
                "best_nist_energy_eV": best["energy_eV"],
                "abs_energy_diff_eV": diff,
            }
        )
        rows.append(base)
    identity_duplicate_rows = len(dataset.levels) - len(identities)
    summary = {
        "adf04_levels": len(dataset.levels),
        "unique_adf_identity_keys": len(identities),
        "duplicate_adf_identity_rows": identity_duplicate_rows,
        "max_adf_identity_occurrences": max(identities.values()) if identities else 0,
        "identity_matched_rows": len(diffs),
        "identity_matched_median_abs_energy_diff_eV": (
            sorted(diffs)[len(diffs) // 2] if diffs else None
        ),
        "identity_matched_max_abs_energy_diff_eV": max(diffs) if diffs else None,
        "unique_both_rows": len(unique_both_diffs),
        "unique_both_median_abs_energy_diff_eV": (
            sorted(unique_both_diffs)[len(unique_both_diffs) // 2]
            if unique_both_diffs
            else None
        ),
        "counts": dict(counts),
        "mapping_scope": (
            "strict configuration+LS+parity+J identity match against NIST rows "
            "with manually parseable LS terms; duplicate ADF identities and NIST "
            "bracket/mixed terms are not uniquely mapped"
        ),
    }
    return rows, summary


def adf11_summary(dataset: Adf11ResearchDataset) -> dict[str, Any]:
    block_rows = []
    for block in dataset.blocks:
        values = [
            value
            for row in block.log10_coefficients
            for value in row
        ]
        constant_density_rows = sum(
            1
            for row in block.log10_coefficients
            if max(row) - min(row) <= 1e-9
        )
        block_rows.append(
            {
                "stage": block.stage,
                "date": block.date,
                "kind": block.kind,
                "iprt": block.iprt,
                "igrd": block.igrd,
                "rows": len(block.log10_coefficients),
                "columns": dataset.density_count,
                "min_log10_coefficient": min(values),
                "max_log10_coefficient": max(values),
                "constant_density_rows": constant_density_rows,
            }
        )
    return {
        "title": dataset.title,
        "iz_max": dataset.iz_max,
        "density_count": dataset.density_count,
        "temperature_count": dataset.temperature_count,
        "stage_min": dataset.stage_min,
        "stage_max": dataset.stage_max,
        "log10_density_min": min(dataset.log10_density_cm3),
        "log10_density_max": max(dataset.log10_density_cm3),
        "log10_temperature_min": min(dataset.log10_temperature_eV),
        "log10_temperature_max": max(dataset.log10_temperature_eV),
        "block_count": len(dataset.blocks),
        "blocks": block_rows,
        "research_only": dataset.research_only,
        "effective_coefficient_only": dataset.effective_coefficient_only,
        "state_resolved_decomposition_allowed": (
            dataset.state_resolved_decomposition_allowed
        ),
        "production_admission": dataset.production_admission,
    }
