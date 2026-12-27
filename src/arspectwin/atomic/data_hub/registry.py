"""Source registry: ingest existing local asset index without copying raw content."""
# ruff: noqa: E501

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .models import AssetLayer, AssetRecord, FileIdentity, QualityState

INDEX_RELATIVE = Path("docs/AKD_LOCAL_DATA_INTAKE_INDEX.json")
CR_DATASET_CANDIDATE = Path(
    "outputs/akd01-akd07/runs/akd23-69d6a7cb38a7/akd29_atomic_kinetic_dataset.json"
)


def default_root(root: Path | None = None) -> Path:
    if root is not None:
        return Path(root).resolve()
    cwd = Path.cwd().resolve()
    if (cwd / INDEX_RELATIVE).is_file():
        return cwd
    package_root = Path(__file__).resolve().parents[4]
    if (package_root / INDEX_RELATIVE).is_file():
        return package_root
    return cwd


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(text, encoding="utf-8", newline="\n")
    temp.replace(path)


def _species_from_asset(asset_id: str, source: str) -> tuple[tuple[str, ...], tuple[int, ...]]:
    text = f"{asset_id} {source}".lower()
    species: list[str] = []
    charges: list[int] = []
    if "ar_iii" in text or "ariii" in text or "ar3" in text:
        species.append("ArIII")
        charges.append(2)
    if "ar_ii" in text or "arii" in text or "ar2" in text:
        species.append("ArII")
        charges.append(1)
    if "ar_i" in text or "ari" in text or " ar1" in text or "ar i" in text or "ar_ar1" in text:
        species.insert(0, "ArI")
        charges.insert(0, 0)
    if not species:
        species = ["ArI", "ArII", "ArIII"]
        charges = [0, 1, 2]
    return tuple(dict.fromkeys(species)), tuple(dict.fromkeys(charges))


def _category_from_asset(asset_id: str, data_class: str) -> str:
    text = f"{asset_id} {data_class}".lower()
    if "adf11" in text or "effective" in text:
        return "effective_coefficient"
    if "recombination" in text or "photoabsorption" in text:
        return "recombination"
    if "adf07" in text:
        return "rate_coefficient"
    if "adf04" in text or "ssh42" in text:
        return "collision_strength"
    if "lxcat" in text or "cross_section" in text:
        return "cross_section"
    if "nist" in text:
        return "atomic_structure"
    if "kinetic" in text or "cr_dataset" in text:
        return "cr_dataset"
    if "fac" in text or "pfac" in text:
        return "mixed"
    return "mixed"


def _process_types(category: str, asset_id: str) -> tuple[str, ...]:
    text = asset_id.lower()
    if category == "atomic_structure":
        return ("levels", "radiative_transitions")
    if category == "cross_section":
        return ("excitation", "ionization", "cross_section")
    if category == "collision_strength":
        return ("excitation", "deexcitation", "effective_collision_strength")
    if category == "rate_coefficient":
        return ("ionization", "rate_coefficient")
    if category == "recombination":
        return ("recombination", "radiative_recombination", "dielectronic_recombination")
    if category == "effective_coefficient":
        return ("effective_ionization", "effective_recombination")
    if "fac" in text:
        return ("structure", "excitation", "ionization", "radiative_recombination")
    return ("mixed",)


def _layer_from_role(role: str) -> AssetLayer:
    if role in ("raw_source", "theory_raw"):
        return role  # type: ignore[return-value]
    if role in ("normalized_candidate", "verified", "frozen_cr_dataset"):
        return role  # type: ignore[return-value]
    return "normalized_candidate"


def _parse_index_assets(root: Path) -> list[AssetRecord]:
    index_path = root / INDEX_RELATIVE
    if not index_path.is_file():
        return []
    payload = json.loads(index_path.read_text(encoding="utf-8"))
    records: list[AssetRecord] = []
    for item in payload.get("assets", []):
        asset_id = str(item["asset_id"])
        source = str(item.get("source", asset_id))
        species, charges = _species_from_asset(asset_id, source)
        data_class = str(item.get("data_class", "mixed"))
        category = _category_from_asset(asset_id, data_class)
        files: list[FileIdentity] = []
        for file_row in item.get("files", []):
            rel_path = str(file_row["path"])
            path = root / rel_path
            exists = path.is_file()
            actual_sha = sha256_file(path) if exists else None
            expected = str(file_row.get("sha256", "")) or None
            if expected is not None and expected.startswith("sha256:"):
                expected = expected[7:]
            files.append(
                FileIdentity(
                    path=rel_path,
                    role=str(file_row.get("role", "raw_source")),
                    bytes=path.stat().st_size if exists else None,
                    sha256=actual_sha,
                    exists=exists and (expected is None or actual_sha == expected),
                    layer=_layer_from_role(str(file_row.get("role", "raw_source"))),
                )
            )
        auth_class = str(item.get("authorization_class", "review_required"))
        layer: AssetLayer = "raw_source"
        if any(f.role == "normalized_candidate" for f in files):
            layer = "normalized_candidate"
        if category == "cr_dataset":
            layer = "frozen_cr_dataset"
        limitations: list[str] = []
        if not item.get("production_admission", False):
            limitations.append("research_only; production_admission=false")
        if item.get("authorization_class") in (
            "restricted_local_research_only",
            "owner_authorized_personal_research_only",
        ):
            limitations.append("restricted/local-only; raw and derived values not for redistribution")
        if asset_id.startswith("open_adas"):
            limitations.append("ADF effective tables must not be split into state-resolved processes")
        records.append(
            AssetRecord(
                asset_id=asset_id,
                name=source,
                source=source,
                version=str(item.get("version", "local-2026-12-24")),
                reference=str(item.get("research_role", source)),
                species=species,
                charge_states=charges,
                category=category,  # type: ignore[arg-type]
                process_types=_process_types(category, asset_id),
                applicability={"temperature_range_eV": "source-dependent", "eedf": "Maxwellian where thermal"},
                files=tuple(files),
                upstream_ids=(),
                derived_from=(),
                review_status=str(item.get("review_status", "not_independently_reviewed")),
                limitations=tuple(limitations),
                license_status=auth_class,
                authorization_class=auth_class,
                redistribution_allowed=item.get("redistribution_allowed", "review_required"),
                production_admission=bool(item.get("production_admission", False)),
                quality_state="research_usable" if item.get("local_research_use_allowed") else "acquired",
                layer=layer,
                tags=("intake_index",),
            )
        )
    return records


def _derived_asset(
    root: Path,
    *,
    asset_id: str,
    name: str,
    source: str,
    species: tuple[str, ...],
    charges: tuple[int, ...],
    category: str,
    process_types: tuple[str, ...],
    layer: AssetLayer,
    files: list[tuple[str, str]],
    limitations: tuple[str, ...],
    upstream_ids: tuple[str, ...] = (),
    quality_state: QualityState = "pending_verification",
    tags: tuple[str, ...] = (),
) -> AssetRecord:
    ids: list[FileIdentity] = []
    for rel_path, role in files:
        path = root / rel_path
        exists = path.is_file()
        ids.append(
            FileIdentity(
                path=rel_path,
                role=role,
                bytes=path.stat().st_size if exists else None,
                sha256=sha256_file(path) if exists else None,
                exists=exists,
                layer=layer,
            )
        )
    return AssetRecord(
        asset_id=asset_id,
        name=name,
        source=source,
        version="akd-2026-12-24",
        reference=f"existing local artifact: {name}",
        species=species,
        charge_states=charges,
        category=category,  # type: ignore[arg-type]
        process_types=process_types,
        applicability={"temperature_range_eV": "1.0-4.5 where tabulated", "eedf": "Maxwellian"},
        files=tuple(ids),
        upstream_ids=upstream_ids,
        derived_from=upstream_ids,
        review_status="pending_independent_review",
        limitations=limitations,
        license_status="independent_local_theoretical_candidate",
        authorization_class="independent_local_theoretical_candidate",
        redistribution_allowed="review_required",
        production_admission=False,
        quality_state=quality_state,
        layer=layer,
        tags=tags,
    )


def _public_local_asset(
    root: Path,
    *,
    asset_id: str,
    name: str,
    source: str,
    species: tuple[str, ...],
    charges: tuple[int, ...],
    process_types: tuple[str, ...],
    files: list[tuple[str, str]],
    limitations: tuple[str, ...],
    tags: tuple[str, ...],
) -> AssetRecord:
    ids: list[FileIdentity] = []
    for rel_path, role in files:
        path = root / rel_path
        exists = path.is_file()
        ids.append(
            FileIdentity(
                path=rel_path,
                role=role,
                bytes=path.stat().st_size if exists else None,
                sha256=sha256_file(path) if exists else None,
                exists=exists,
                layer="raw_source",
            )
        )
    return AssetRecord(
        asset_id=asset_id,
        name=name,
        source=source,
        version="local-retrieved-2026-12-24",
        reference=f"public atomic data source: {source}",
        species=species,
        charge_states=charges,
        category="cross_section",
        process_types=process_types,
        applicability={"temperature_range_eV": "1.0-4.5 for effective comparison", "eedf": "Maxwellian integration"},
        files=tuple(ids),
        upstream_ids=(),
        derived_from=(),
        review_status="pending_independent_review",
        limitations=limitations,
        license_status="public_scientific_data_with_review",
        authorization_class="public_scientific_data_with_review",
        redistribution_allowed="review_required",
        production_admission=False,
        quality_state="pending_verification",
        layer="raw_source",
        tags=tags,
    )


class SourceRegistry:
    """Register existing local assets and derived theory/CR artifacts."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = default_root(root)
        self._assets: dict[str, AssetRecord] = {}
        self.refresh()

    def refresh(self) -> None:
        self._assets = {item.asset_id: item for item in _parse_index_assets(self.root)}
        derived = [
            _derived_asset(
                self.root,
                asset_id="fac_akd33_ar2_excitation_ionization",
                name="AKD-33 FAC Ar II excited-state excitation/ionization",
                source="FAC 1.1.5 WSL pfac local run (AKD-33)",
                species=("ArII", "ArIII"),
                charges=(1, 2),
                category="rate_coefficient",
                process_types=("excitation", "ionization"),
                layer="theory_raw",
                files=[
                    ("outputs/akd01-akd07/fac/akd33/ar2/ar2_ci/ar2_ci.lev", "theory_raw"),
                    ("outputs/akd01-akd07/fac/akd33/ar2/ar2_ci/ar2_ci.cir", "theory_raw"),
                    ("outputs/akd01-akd07/fac/akd33/ar2/ar2_ci/pfac_meta.json", "theory_raw"),
                ],
                limitations=(
                    "FAC distorted-wave theoretical candidate; absolute rate units and state mapping pending verification",
                    "no experimental validation; not admitted to production",
                ),
                upstream_ids=("open_adas_adf07_szd97",),
                tags=("fac", "akd33", "4D4F"),
            ),
            _derived_asset(
                self.root,
                asset_id="fac_akd18_ar2_large_structure_rates",
                name="AKD-18 FAC Ar II large-config structure and rates",
                source="FAC 1.1.5 WSL pfac local run (AKD-18)",
                species=("ArII", "ArIII"),
                charges=(1, 2),
                category="mixed",
                process_types=("levels", "excitation", "ionization"),
                layer="theory_raw",
                files=[
                    ("outputs/akd01-akd07/fac/akd18/ar2_large/ar2_large.lev", "theory_raw"),
                    ("outputs/akd01-akd07/fac/akd18/ar2_large/ar2_large.cer", "theory_raw"),
                    ("outputs/akd01-akd07/fac/akd18/ar2_large/ar2_large.cir", "theory_raw"),
                ],
                limitations=("configuration-space convergence audit output; unvalidated absolute data",),
                upstream_ids=("fac_akd33_ar2_excitation_ionization",),
                tags=("fac", "akd18", "structure"),
            ),
            _derived_asset(
                self.root,
                asset_id="fac_akd42_43_4d4f_derived_candidate",
                name="AKD-42/43 derived FAC Ar II 4D/4F ionization candidate",
                source="Derived from FAC AKD-18/33 local outputs",
                species=("ArII",),
                charges=(1,),
                category="rate_coefficient",
                process_types=("ionization",),
                layer="normalized_candidate",
                files=[
                    ("docs/AKD_42_AR1_AR2_CROSSCHECKS_SUMMARY.json", "normalized_candidate"),
                    ("docs/AKD_43_AR2_4D4F_487P99_SUMMARY.json", "normalized_candidate"),
                ],
                limitations=(
                    "derived candidate used only in research scenario; absolute scale and shape disputed vs ADF07",
                    "FAC output unit convention requires explicit verification before admission",
                ),
                upstream_ids=("fac_akd33_ar2_excitation_ionization", "open_adas_adf07_szd97"),
                quality_state="research_usable",
                tags=("fac", "akd42", "akd43", "4D4F"),
            ),
            _derived_asset(
                self.root,
                asset_id="akd17_state_mapping_and_nist_transitions",
                name="AKD-17 53-state NIST target mapping and selected transition identities",
                source="AKD-17 local mapping/identity tables",
                species=("ArI", "ArII", "ArIII"),
                charges=(0, 1, 2),
                category="mixed",
                process_types=("levels", "radiative_transitions", "state_mapping"),
                layer="normalized_candidate",
                files=[
                    ("outputs/akd01-akd07/runs/akd17-a17b2c3d4e5f/akd17_target_states.csv", "normalized_candidate"),
                    ("outputs/akd01-akd07/runs/akd17-a17b2c3d4e5f/akd17_nist_selected_transition_identities.csv", "normalized_candidate"),
                ],
                limitations=(
                    "NIST mapping is a research target-state selection; 40 no-A pairs and source-order conflicts remain explicit",
                ),
                upstream_ids=("nist_ar_i_vacuum", "nist_ar_ii_vacuum", "nist_ar_iii_vacuum"),
                quality_state="research_usable",
                tags=("akd17", "state_mapping"),
            ),
            _derived_asset(
                self.root,
                asset_id="baseline_ar_i_ii_53state_cr_dataset",
                name="Baseline Ar I/II/III 53-state research CR AtomicKineticDataset",
                source="AKD-23 research CR-Full v1.0 dataset",
                species=("ArI", "ArII", "ArIII"),
                charges=(0, 1, 2),
                category="cr_dataset",
                process_types=(
                    "excitation",
                    "deexcitation",
                    "ionization",
                    "recombination",
                    "radiative",
                ),
                layer="frozen_cr_dataset",
                files=[
                    (CR_DATASET_CANDIDATE.as_posix(), "frozen_cr_dataset"),
                    ("docs/AKD_19_23_CR_FULL_SUMMARY.json", "frozen_cr_dataset"),
                ],
                limitations=(
                    "research baseline with C-grade unresolved RR/DR/TBR and excitation-state ionization",
                    "not physically converged; preserved read-only for reproduction",
                ),
                upstream_ids=(
                    "nist_ar_i_vacuum",
                    "nist_ar_ii_vacuum",
                    "nist_ar_iii_vacuum",
                    "lxcat_puech_ar",
                    "open_adas_adf04_ssh42_ar2",
                    "open_adas_adf07_dere07",
                    "open_adas_adf07_szd97",
                ),
                quality_state="research_usable",
                tags=("cr_baseline", "akd23"),
            ),
        ]
        for item in derived:
            self._assets[item.asset_id] = item
        publics = [
            _public_local_asset(
                self.root,
                asset_id="nifs_aladdin_ar_ionization",
                name="NIFS ALADDIN evaluated Ar ground-state ionization cross sections",
                source="NIFS ALADDIN database (BELFAST/JPCRD-17/88 evaluated, ACC=B)",
                species=("ArI", "ArII"),
                charges=(0, 1),
                process_types=("ionization", "cross_section"),
                files=[
                    ("data/raw/nifs_aladdin_20261224/aladdin_ar1_ground_ionization_20707.html", "raw_source"),
                    ("data/raw/nifs_aladdin_20261224/aladdin_ar2_ground_ionization_20842.html", "raw_source"),
                    ("data/raw/nifs_aladdin_20261224/aladdin_ar_ionization_index.html", "raw_source"),
                ],
                limitations=(
                    "ground-state ionization only (Ar+00, Ar+01); no excited-state/resolved partial channels",
                    "free public NIFS data with citation/acknowledgement; redistribution reviewed before use",
                    "raw HTML local-only; production_admission=false",
                ),
                tags=("nifs", "aladdin", "ionization", "cross_section"),
            ),
            _public_local_asset(
                self.root,
                asset_id="nifs_ieej_ar_cross_sections",
                name="NIFS/IEEJ recommended electron collision cross sections for Ar",
                source="NIFS IEEJ recommended data set (IEEJ Technical Report #853, 2001)",
                species=("ArI",),
                charges=(0,),
                process_types=("elastic", "excitation", "ionization", "cross_section"),
                files=[
                    ("data/raw/nifs_ieej_ar_20261224/Ar.dat", "raw_source"),
                ],
                limitations=(
                    "IEEJ grouped excitation channels (6 groups) are not state-resolved mappings",
                    "compiled for Boltzmann transport; screening-level independent cross-check only",
                    "free public NIFS/IEEJ data with citation; redistribution reviewed before use",
                    "raw file local-only; production_admission=false",
                ),
                tags=("nifs", "ieej", "cross_section", "ar1"),
            ),
        ]
        for item in publics:
            self._assets[item.asset_id] = item
        ochkin_path = self.root / "data/raw/ochkin_20261224/ochkin_table5p3_ar1_metastable.csv"
        ochkin_exists = ochkin_path.is_file()
        self._assets["ochkin_table5p3_ar1_metastable"] = AssetRecord(
            asset_id="ochkin_table5p3_ar1_metastable",
            name="Ochkin Table 5.3 Ar I metastable transition print transcription",
            source="Vladimir N. Ochkin, Spectroscopy of Low Temperature Plasma, Wiley-VCH 2009, Table 5.3 p.253",
            version="print-transcription-2026-12-24",
            reference="Local manual transcription for research cross-check; secondary rounded print compilation; not redistributed.",
            species=("ArI",),
            charge_states=(0,),
            category="radiative_transition",
            process_types=("radiative_transition", "oscillator_strength"),
            applicability={"temperature_range_eV": "not applicable (transition probabilities)", "note": "visible/NIR Ar I metastable transitions"},
            files=(
                FileIdentity(
                    path=ochkin_path.relative_to(self.root).as_posix(),
                    role="raw_source",
                    bytes=ochkin_path.stat().st_size if ochkin_exists else None,
                    sha256=sha256_file(ochkin_path) if ochkin_exists else None,
                    exists=ochkin_exists,
                    layer="raw_source",
                ),
            ),
            upstream_ids=(),
            derived_from=(),
            review_status="pending_independent_review",
            limitations=(
                "secondary rounded print compilation; not primary evaluated data",
                "wavelength medium unspecified in transcription; compare carefully with NIST vacuum values",
                "local transcription only; copyrighted book not redistributed",
                "production_admission=false",
            ),
            license_status="copyrighted_book_local_research_transcription_only",
            authorization_class="copyrighted_book_local_research_transcription_only",
            redistribution_allowed=False,
            production_admission=False,
            quality_state="pending_verification",
            layer="raw_source",
            tags=("print_source", "ochkin", "ar1", "metastable"),
        )

        mcelroy_record_path = self.root / "docs/MCELROY_2024_AR2_SOURCE_RECORD.json"
        mcelroy_record: dict[str, Any] = {}
        if mcelroy_record_path.is_file():
            mcelroy_record = json.loads(mcelroy_record_path.read_text(encoding="utf-8"))
        mcelroy_raw_rel = str(
            mcelroy_record.get("raw_file", {}).get(
                "local_source_path",
                "data/raw/mcelroy_ar2_2024/ar_ii_correct_bp_3.dat",
            )
        )
        mcelroy_expected_sha = str(
            mcelroy_record.get("raw_file", {}).get(
                "sha256",
                "2326a928c4cb42478844e59eafa69d3604003bc48b6b22d55472b086d6791100",
            )
        )
        mcelroy_raw_path = self.root / mcelroy_raw_rel
        mcelroy_raw_exists = mcelroy_raw_path.is_file()
        mcelroy_actual_sha = sha256_file(mcelroy_raw_path) if mcelroy_raw_exists else None
        mcelroy_identity_ok = bool(
            mcelroy_raw_exists and mcelroy_actual_sha == mcelroy_expected_sha
        )
        mcelroy_authorization = str(
            mcelroy_record.get(
                "authorization_scope",
                "Author permits commercial and non-commercial use with mandatory citation of DOI 10.1016/j.jqsrt.2024.109080.",
            )
        )
        mcelroy_date = str(mcelroy_record.get("authorization_date", "2026-12-27"))
        mcelroy_citation = str(
            mcelroy_record.get(
                "citation",
                "McElroy 2024, Journal of Quantitative Spectroscopy and Radiative Transfer, DOI: 10.1016/j.jqsrt.2024.109080",
            )
        )
        mcelroy_license = str(
            mcelroy_record.get(
                "license_status",
                "author_authorized_commercial_and_noncommercial_citation_required",
            )
        )
        self._assets["mcelroy_ar2_2024_correct_bp_3"] = AssetRecord(
            asset_id="mcelroy_ar2_2024_correct_bp_3",
            name="McElroy 2024 Ar II ADF04 ITYP=3 fixed-column collision-strength dataset",
            source="McElroy 2024 Ar II ADF04 ITYP=3 dataset (ar_ii_correct_bp_3.dat; DOI 10.1016/j.jqsrt.2024.109080)",
            version=str(
                mcelroy_record.get("source_version", "ar_ii_correct_bp_3.dat")
            ),
            reference=(
                f"{mcelroy_citation}; authorization: {mcelroy_authorization} "
                f"authorization_date={mcelroy_date}; see docs/MCELROY_2024_AR2_SOURCE_RECORD.json and data/manifests/mcelroy_ar2_2024.yaml"
            ),
            species=("ArII",),
            charge_states=(1,),
            category="mixed",
            process_types=(
                "levels",
                "excitation",
                "deexcitation",
                "effective_collision_strength",
                "radiative_transition",
            ),
            applicability={
                "temperature_K": [5000.0, 5000000.0],
                "temperature_eV": [0.4308666, 430.8666],
                "eedf": "Maxwellian (ADF04 ITYP=3 effective collision strengths)",
                "source_levels": 250,
            },
            files=(
                FileIdentity(
                    path=mcelroy_raw_rel,
                    role="raw_source",
                    bytes=mcelroy_raw_path.stat().st_size if mcelroy_raw_exists else None,
                    sha256=mcelroy_actual_sha,
                    exists=mcelroy_identity_ok,
                    layer="raw_source",
                ),
            ),
            upstream_ids=(),
            derived_from=(),
            review_status="machine_parsed_pending_human_review",
            limitations=(
                "author-authorized commercial and non-commercial use with mandatory DOI citation; raw byte file local-only in this repository",
                "Upsilon is an effective collision strength (dimensionless), not a cross section; signed Born/Bethe limit is retained separately and never treated as Upsilon",
                "source level indices require explicit LSJ/parity/parent/NIST energy audit before CR state mapping; no sequence-only mapping allowed",
                "research candidate only; production_admission=false and default crv12_306state remains unchanged pending approval",
            ),
            license_status=mcelroy_license,
            authorization_class=mcelroy_license,
            redistribution_allowed=str(
                mcelroy_record.get(
                    "redistribution_allowed",
                    "authorized_commercial_and_noncommercial_with_citation",
                )
            ),
            production_admission=False,
            quality_state="pending_verification",
            layer="raw_source",
            tags=("mcelroy", "ar2", "adf04", "author_authorized"),
        )

    def all_assets(self) -> tuple[AssetRecord, ...]:
        return tuple(self._assets.values())

    def get(self, asset_id: str) -> AssetRecord:
        if asset_id not in self._assets:
            raise KeyError(f"unknown asset_id: {asset_id}")
        return self._assets[asset_id]

    def register(self, record: AssetRecord) -> None:
        self._assets[record.asset_id] = record

    def missing_files(self) -> list[dict[str, str]]:
        missing: list[dict[str, str]] = []
        for asset in self._assets.values():
            for file_id in asset.files:
                if not file_id.exists:
                    missing.append({"asset_id": asset.asset_id, "path": file_id.path, "role": file_id.role})
        return missing

    def query(
        self,
        *,
        species: str | None = None,
        process: str | None = None,
        source: str | None = None,
        quality_state: str | None = None,
        layer: str | None = None,
        category: str | None = None,
    ) -> tuple[AssetRecord, ...]:
        rows = []
        for asset in self._assets.values():
            if species and species not in asset.species:
                continue
            if process and not any(process.lower() in item.lower() for item in asset.process_types):
                continue
            if source and source.lower() not in f"{asset.source} {asset.asset_id}".lower():
                continue
            if quality_state and asset.quality_state != quality_state:
                continue
            if layer and asset.layer != layer:
                continue
            if category and asset.category != category:
                continue
            rows.append(asset)
        return tuple(rows)

    def summary(self) -> dict[str, Any]:
        assets = self.all_assets()
        return {
            "root": str(self.root),
            "asset_count": len(assets),
            "by_layer": {layer: sum(1 for a in assets if a.layer == layer) for layer in sorted({a.layer for a in assets})},
            "by_category": {cat: sum(1 for a in assets if a.category == cat) for cat in sorted({a.category for a in assets})},
            "missing_files": self.missing_files(),
        }
