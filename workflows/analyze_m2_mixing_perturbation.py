"""Saved-only finite responses and same-alpha adjacent-temperature scores."""

import argparse
import json
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.identifiability.deterministic_spectrum_distance import compare_saved_spectra
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import checked_parent

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "reports/m2_mixing_perturbation_20261027_v0.1.0"
VERIFIED = ROOT / "reports/m2_mixing_perturbation_verification_20261027_v0.1.0/verification.json"
DONOR = ROOT / "reports/m2_donor_budget_20261026_v0.1.0"
LOCAL = ROOT / "reports/m2_local_temperature_nodes_20261026_v0.1.1"
MANIFEST = "mixing-analysis.manifest.json"


def finite_log_secant(low: ArrayLike, high: ArrayLike) -> NDArray[np.float64]:
    a, b = np.asarray(low, dtype=float), np.asarray(high, dtype=float)
    if (
        a.ndim != 1
        or a.size == 0
        or b.shape != a.shape
        or not np.isfinite(a).all()
        or not np.isfinite(b).all()
        or np.any(a <= 0)
        or np.any(b <= 0)
    ):
        raise ValueError("matching nonempty positive finite vectors required")
    return np.asarray((np.log(b) - np.log(a)) / (2 * np.log(1.25)), dtype=np.float64)


def score_scenario(spectra: dict[float, dict[str, Any]], *, dark: float) -> list[dict[str, Any]]:
    if set(spectra) != {2.25, 2.5, 2.75}:
        raise ValueError("same-scenario2.25/2.5/2.75 spectra required")
    rows = []
    for domain, key, offset in (
        ("line_radiance", "line_radiance_W_m2_sr", 0.0),
        ("pixel_counts", "expected_linear_counts", dark),
    ):
        query = np.asarray(spectra[2.5][key])
        for te in (2.25, 2.75):
            candidate = np.asarray(spectra[te][key])
            distance = compare_saved_spectra(query, candidate, dark_counts=offset)
            for mode in ("fixed", "profiled"):
                scale = 1.0 if mode == "fixed" else distance.brightness_scale
                rows.append(
                    dict(
                        query_temperature_eV=2.5,
                        temperature_eV=te,
                        domain=domain,
                        mode=mode,
                        brightness_scale=scale,
                        raw_sse=getattr(distance, mode + "_sse"),
                        relative_l2=getattr(distance, mode + "_relative_l2"),
                        residual=(query - offset) - scale * (candidate - offset),
                    )
                )
    return rows


def build(output: Path) -> dict[str, Any]:
    start = perf_counter()
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [PARENT, VERIFIED, DONOR, LOCAL])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("independent output outside frozen artifacts required")
    parent, bindings = checked_parent(PARENT, "mixing-perturbation.manifest.json")
    verification = read_json(VERIFIED)
    if verification["status"] != "passed" or verification["manifest"] != pin(
        PARENT / "mixing-perturbation.manifest.json"
    ):
        raise ValueError("matching completed H2 verification required")
    for directory, name in (
        (DONOR, "donor-budget.manifest.json"),
        (LOCAL, "local-nodes.manifest.json"),
    ):
        _, extra = checked_parent(directory, name)
        bindings.extend(extra)
    sources = merge_sources(
        [
            *bindings,
            pin(VERIFIED),
            pin(Path(__file__)),
            pin(ROOT / "tests/test_mixing_perturbation_analysis.py"),
            pin(ROOT / "src/arspectwin/identifiability/deterministic_spectrum_distance.py"),
        ]
    )
    parallel_check(sources)
    spec = read_json(PARENT / "request.snapshot.json")["fixed_conditions"]
    atomic = load_atomic_snapshot(Path(spec["atomic_path"])).snapshot
    dark = (
        spec["spectrum_request"]["instrument"]["exposure_s"]
        * spec["spectrum_request"]["instrument"]["dark_rate_counts_s"]
    )
    meta = json.loads((PARENT / "baselines.json").read_text(encoding="utf-8"))
    with np.load(PARENT / "baselines.npz", allow_pickle=False) as z:
        base = {k: z[k] for k in z.files}
    states = list(base["state_ids"])
    donor_index = states.index("ar-i-level-6d4b0125ffa8")
    links = _rows(DONOR / "dominant-link.csv")
    observables: list[dict[str, Any]] = [
        dict(kind="population", identity=str(s), wavelength_nm=None) for s in states
    ]
    observables.extend(
        dict(kind="line_radiance", identity=t.transition_id, wavelength_nm=t.wavelength_nm)
        for t in atomic.transitions
    )
    observables.append(dict(kind="donor_flux", identity=links[0]["process_id"], wavelength_nm=None))
    data = {}
    values = {}
    responses = []
    secants = []
    scores = []
    ordering = []
    residuals: dict[str, list[Any]] = {"line_radiance": [], "pixel_counts": []}
    residual_keys: dict[str, list[str]] = {"line_radiance": [], "pixel_counts": []}
    for b in meta:
        bi = b["baseline_index"]
        policy = b["onset_policy"]
        te = b["temperature_eV"]
        key = (policy, "baseline", 1.0, te)
        data[key] = {
            k: base[k][bi]
            for k in ("population_fraction", "line_radiance_W_m2_sr", "expected_linear_counts")
        }
        link = next(
            r for r in links if (r["onset_policy"], float(r["temperature_eV"])) == (policy, te)
        )
        flux = float(link["rate_s"]) * base["population_fraction"][bi, donor_index]
        np.testing.assert_allclose(flux, float(link["normalized_flux_s"]), rtol=1e-12, atol=0)
        values[key] = np.r_[
            data[key]["population_fraction"], data[key]["line_radiance_W_m2_sr"], flux
        ]
    cases = read_json(PARENT / "request.snapshot.json")["cases"]
    for i, c in enumerate(cases):
        key = (c["onset_policy"], c["scope"], c["factor"], c["temperature_eV"])
        with np.load(PARENT / f"case-{i:02d}.npz", allow_pickle=False) as z:
            data[key] = {
                k: z[k]
                for k in ("population_fraction", "line_radiance_W_m2_sr", "expected_linear_counts")
            }
        link = next(
            r for r in links if (r["onset_policy"], float(r["temperature_eV"])) == (key[0], key[3])
        )
        flux = float(link["rate_s"]) * data[key]["population_fraction"][donor_index]
        values[key] = np.r_[
            data[key]["population_fraction"], data[key]["line_radiance_W_m2_sr"], flux
        ]
        reference = values[key[0], "baseline", 1.0, key[3]]
        for j, o in enumerate(observables):
            y = float(values[key][j])
            y0 = float(reference[j])
            responses.append(
                dict(
                    case_index=i,
                    onset_policy=key[0],
                    scope=key[1],
                    factor=key[2],
                    temperature_eV=key[3],
                    observable_index=j,
                    **o,
                    baseline=y0,
                    value=y,
                    delta=y - y0,
                    fractional_change=None if y0 == 0 else y / y0 - 1,
                )
            )
    for policy in ("zero_onset", "clipped_table"):
        for scope in ("all_six_pairs", "donor_incident_three_pairs"):
            for te in (2.25, 2.5, 2.75):
                lo, hi = values[policy, scope, 0.8, te], values[policy, scope, 1.25, te]
                for j, o in enumerate(observables):
                    slope = (
                        None
                        if min(lo[j], hi[j]) <= 0
                        else float(finite_log_secant([lo[j]], [hi[j]])[0])
                    )
                    secants.append(
                        dict(
                            onset_policy=policy,
                            scope=scope,
                            temperature_eV=te,
                            observable_index=j,
                            **o,
                            low=float(lo[j]),
                            high=float(hi[j]),
                            finite_log_secant=slope,
                            zero_value_raw_delta=float(hi[j] - lo[j]),
                        )
                    )
        for scope, factor in (
            ("baseline", 1.0),
            ("all_six_pairs", 0.8),
            ("all_six_pairs", 1.25),
            ("donor_incident_three_pairs", 0.8),
            ("donor_incident_three_pairs", 1.25),
        ):
            rows = score_scenario(
                {te: data[policy, scope, factor, te] for te in (2.25, 2.5, 2.75)}, dark=dark
            )
            for row in rows:
                row.update(onset_policy=policy, scope=scope, factor=factor)
                domain = row["domain"]
                row["residual_index"] = len(residuals[domain])
                residuals[domain].append(row.pop("residual"))
                residual_keys[domain].append(
                    f"{policy}/{scope}/{factor}/{row['temperature_eV']}/{row['mode']}"
                )
                scores.append(row)
            for domain in ("line_radiance", "pixel_counts"):
                for mode in ("fixed", "profiled"):
                    pair = [r for r in rows if (r["domain"], r["mode"]) == (domain, mode)]
                    low, high = sorted(pair, key=lambda r: r["temperature_eV"])
                    delta = low["raw_sse"] - high["raw_sse"]
                    ordering.append(
                        dict(
                            onset_policy=policy,
                            scope=scope,
                            factor=factor,
                            domain=domain,
                            mode=mode,
                            sse_2p25=low["raw_sse"],
                            sse_2p75=high["raw_sse"],
                            delta_sse=delta,
                            preferred_temperature_eV=2.25
                            if delta < 0
                            else 2.75
                            if delta > 0
                            else "tie",
                        )
                    )
    old = _rows(LOCAL / "holdout-scores.csv")
    for row in scores:
        if row["scope"] != "baseline":
            continue
        match = next(
            r
            for r in old
            if (r["onset_policy"], r["domain"], r["mode"], float(r["temperature_eV"]))
            == (row["onset_policy"], row["domain"], row["mode"], row["temperature_eV"])
        )
        for field in ("raw_sse", "brightness_scale", "relative_l2"):
            if row[field] != float(match[field]):
                raise ValueError("baseline scores must exactly reproduce C")
    root.mkdir(parents=True, exist_ok=False)
    m = dict(
        status="running",
        error=None,
        created_at=now(),
        source_bindings=sources,
        parent_identity=parent["content_sha256"],
        new_rate_averages=0,
        population_solves=0,
        full_spectrum_forwards=0,
        analytic_brightness_projections=40,
    )
    atomic_json(root / MANIFEST, m)
    try:
        for name, rows in (
            ("responses.csv", responses),
            ("finite-secants.csv", secants),
            ("scores.csv", scores),
            ("ordering.csv", ordering),
        ):
            _csv(root / name, rows)
        atomic_json(
            root / "observables.json",
            dict(
                observables=observables,
                residual_sign="query-dark-a*(candidate-dark)",
                known_dark_counts=dark,
                finite_interval=[0.8, 1.25],
            ),
        )
        np.savez_compressed(
            root / "residuals.npz",
            line_residual=np.stack(residuals["line_radiance"]),
            pixel_residual=np.stack(residuals["pixel_counts"]),
            line_keys=np.array(residual_keys["line_radiance"]),
            pixel_keys=np.array(residual_keys["pixel_counts"]),
        )
        figures(root, data, base, meta, ordering)
        for lang in ("zh", "en"):
            text = (
                "# 4s混合有限扰动分析\n\n保存结果后处理，不作因果、置信区间或实测精度结论。"
                if lang == "zh"
                else "# Finite4s-mixing perturbation analysis\n\n"
                "Saved-only accounting;no causal,confidence-interval "
                "or experimental-accuracy claim."
            )
            text += (
                "\n\n[Responses](responses.csv) · [Finite secants](finite-secants.csv) · "
                "[Raw SSE](scores.csv) · [Ordering](ordering.csv)\n\n"
            )
            text += "![Spectra](spectra.png)\n\n![Temperature ordering](ordering.png)\n"
            (root / f"results.{lang}.md").write_text(text, encoding="utf-8")
        parallel_check(sources)
        m.update(
            status="completed",
            completed_at=now(),
            elapsed_s=perf_counter() - start,
            response_rows=len(responses),
            secant_rows=len(secants),
            score_rows=len(scores),
            ordering_rows=len(ordering),
        )
    except Exception as error:
        m.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        m["output_hashes"] = {
            p.name: pin(p)["sha256"] for p in root.iterdir() if p.name != MANIFEST
        }
        m["content_sha256"] = digest({k: v for k, v in m.items() if k != "content_sha256"})
        atomic_json(root / MANIFEST, m)
    return m


def figures(
    root: Path,
    data: dict[Any, Any],
    base: dict[str, Any],
    meta: list[dict[str, Any]],
    ordering: list[dict[str, Any]],
) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(12, 7.5), layout="constrained")
    nm = base["pixel_centers_m"] * 1e9
    for pi, policy in enumerate(("zero_onset", "clipped_table")):
        for si, scope in enumerate(("all_six_pairs", "donor_incident_three_pairs")):
            ax = axes[pi, si]
            for label, factor, color in (
                ("0.8", 0.8, "#44877A"),
                ("1 (saved baseline)", 1.0, "#34576F"),
                ("1.25", 1.25, "#C57C36"),
            ):
                key = (policy, "baseline" if factor == 1 else scope, factor, 2.5)
                ax.plot(
                    nm,
                    data[key]["expected_linear_counts"],
                    lw=0.9,
                    label=f"alpha={label}",
                    color=color,
                )
            ax.set(
                xlim=(650, 1100),
                xlabel="Air wavelength / nm",
                ylabel="Expected counts / pixel",
                title=f"{policy} | {'Six pairs' if si == 0 else 'Three donor pairs'}",
            )
            ax.legend(fontsize=8)
    fig.suptitle(
        "Te=2.5 eV; fixed ne/beta/instrument | expected signal + dark; no random noise", fontsize=11
    )
    for ext in ("png", "svg"):
        fig.savefig(root / f"spectra.{ext}", dpi=170)
    plt.close(fig)
    fig, axes = plt.subplots(2, 2, figsize=(12, 7.5), layout="constrained")
    for pi, policy in enumerate(("zero_onset", "clipped_table")):
        for di, domain in enumerate(("line_radiance", "pixel_counts")):
            ax = axes[pi, di]
            for scope, color, label in (
                ("all_six_pairs", "#34576F", "Six pairs"),
                ("donor_incident_three_pairs", "#C57C36", "Donor pairs"),
            ):
                for mode, style in (("fixed", "-"), ("profiled", "--")):
                    selected = [
                        r
                        for r in ordering
                        if (r["onset_policy"], r["domain"], r["mode"]) == (policy, domain, mode)
                        and r["scope"] in (scope, "baseline")
                    ]
                    selected.sort(key=lambda r: r["factor"])
                    ax.plot(
                        [r["factor"] for r in selected],
                        [r["delta_sse"] for r in selected],
                        style,
                        marker="o",
                        ms=4,
                        color=color,
                        label=f"{label}; {mode}",
                    )
            ax.axhline(0, color="#888888", lw=0.7)
            ax.set(
                xticks=[0.8, 1.0, 1.25],
                xlabel="Paired multiplier alpha",
                ylabel="SSE(2.25) - SSE(2.75)",
                title=f"{policy} | {domain}",
            )
            ax.ticklabel_format(axis="y", style="sci", scilimits=(0, 0))
            ax.legend(fontsize=7)
    fig.suptitle(
        "Same-alpha query at Te=2.5 eV | raw unweighted SSE; positive favors2.75 eV", fontsize=11
    )
    for ext in ("png", "svg"):
        fig.savefig(root / f"ordering.{ext}", dpi=170)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    m = build(parser.parse_args().output)
    print(
        {
            key: m[key]
            for key in (
                "status",
                "response_rows",
                "secant_rows",
                "score_rows",
                "ordering_rows",
                "elapsed_s",
            )
        }
    )


if __name__ == "__main__":
    main()
