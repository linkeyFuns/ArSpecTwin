"""Export signed residual arrays and scientific figures without refitting or solving."""

import argparse
import csv
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_pixel_residual_assets import COLORS
from arspectwin.platform.m2_saved_nodes import SavedTemperatureNodes
from arspectwin.platform.m2_saved_pixel_residuals import SavedPixelResiduals
from arspectwin.simulate.m1_planned_exposure_job import safe_output


def export(output: Path) -> dict[str, Any]:
    nodes = SavedTemperatureNodes()
    app = SavedPixelResiduals(nodes)
    root = output.resolve()
    safe_output(root, list({p.parent for p in nodes.artifacts.values()}))
    root.mkdir(parents=True, exist_ok=False)
    sources = merge_sources(
        [
            *app.sources,
            pin(Path(__file__)),
            pin(
                Path(__file__).resolve().parents[1]
                / "src/arspectwin/platform/m2_pixel_residual_assets.py"
            ),
        ]
    )
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        source_bindings=sources,
        created_utc=now(),
        new_forwards=0,
        new_fits=0,
    )
    try:
        views = [app.view(p) for p in app.views]
        rows = []
        arrays = {}
        for view in views:
            policy = view["policy"]
            residuals = view["pixel_residuals"]
            arrays[policy + "--wavelength_nm"] = np.asarray(residuals["wavelength_nm"])
            for case in residuals["cases"]:
                token = f"{policy}--{case['temperature_eV']}--{case['mode']}"
                arrays[token] = np.asarray(case["residual"])
                rows.append(
                    dict({k: v for k, v in case.items() if k != "residual"}, onset_policy=policy)
                )
        with (root / "residual-summary.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        np.savez_compressed(root / "residuals.npz", allow_pickle=False, **arrays)
        for name, bounds in (("full", (650.0, 1100.0)), ("zoom", (745.0, 825.0))):
            fig, axes = plt.subplots(2, 2, figsize=(12, 7), layout="constrained")
            for pi, view in enumerate(views):
                residuals = view["pixel_residuals"]
                wavelengths = np.asarray(residuals["wavelength_nm"])
                mask = (wavelengths >= bounds[0]) & (wavelengths <= bounds[1])
                for mi, mode in enumerate(("fixed", "profiled")):
                    ax = axes[pi, mi]
                    limit = residuals["symmetric_limits_counts"][mode] or 1.0
                    for case in sorted(residuals["cases"], key=lambda c: c["temperature_eV"]):
                        if case["mode"] == mode:
                            ax.plot(
                                wavelengths[mask],
                                np.asarray(case["residual"])[mask],
                                color=COLORS[case["temperature_eV"]],
                                lw=0.8,
                                label=f"Te={case['temperature_eV']:g} eV, "
                                f"a={case['brightness_scale']:.6g}",
                            )
                    ax.axhline(0, color="#788895", lw=0.5)
                    ax.set(
                        xlim=bounds,
                        ylim=(-1.05 * limit, 1.05 * limit),
                        title=f"{view['policy']} / {mode}",
                        xlabel="Air wavelength / nm",
                        ylabel="Scaled candidate − query / counts per pixel",
                    )
                    ax.legend(fontsize=8)
            for extension in ("png", "svg"):
                fig.savefig(root / f"residuals-{name}.{extension}", dpi=170)
            plt.close(fig)
        for language, description in (
            ("zh", "8条有符号残差；正值表示候选偏高。使用保存a与暗计数扣除；未重新拟合。"),
            (
                "en",
                "Eight signed residuals; positive means candidate high. "
                "Saved a, dark removed; no refitting.",
            ),
        ):
            (root / f"results.{language}.md").write_text(
                f"# Signed pixel residuals / 有符号像素残差\n\n{description}\n\n"
                "r=a(c−d)−(q−d), d=0.02 counts; query Te=2.5eV.\n\n"
                "![Full range](residuals-full.png)\n\n![Zoom](residuals-zoom.png)\n",
                encoding="utf-8",
            )
        app.check()
        manifest.update(
            status="completed",
            cases=8,
            exact_sse_matches=sum(r["sse_difference"] == 0 for r in rows),
            output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir()},
        )
    except Exception as error:
        manifest.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        manifest["content_sha256"] = digest(manifest)
        atomic_json(root / "pixel-residuals.manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    result = export(parser.parse_args().output)
    print(result["status"], result["cases"], result["exact_sse_matches"])


if __name__ == "__main__":
    main()
