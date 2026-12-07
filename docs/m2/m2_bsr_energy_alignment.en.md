# BSR62339: energy provenance and compatibility diagnosis

2026-10-28 · EBSR1–3 · [中文](m2_bsr_energy_alignment.zh.md)

## Finding

The exported1.772eV loss closes against the official2016 ground-excitation metadata: process62274 gives11.624eV for1s4 and62282 gives13.396eV for2p5. All12 comparable upward channels close against the same-date ground entries at displayed precision. Raw files, the parser and the local atomic snapshot are unchanged.

This establishes a source-metadata relationship, not the physical history of those energies or a justified axis transformation. The2014 paper's theory column is a third description; a generic theoretical-threshold correction is not established.

| Description | Lower1s4 / eV | Upper2p5 / eV | Separation / eV | Evidence |
|---|---:|---:|---:|---|
| Local bound snapshot | 11.62359272 | 13.27303810 | 1.64944538 | Existing file/hash |
| LXCat2016 displayed entries | 11.624 | 13.396 | 1.772 | Actual official HTTP200 page; loss matches original TXT |
| Paper2014 TableI theory | 11.794 | 13.326 | 1.532 | Publisher-indexed table text, no visually verified PDF |
| Paper2014 TableI experiment | 11.624 | 13.273 | 1.649 | Same index, three decimal places |

Official routes: [ground selection](https://us.lxcat.net/data/preselect.php?a=1&b=37&d=2&t=cs), [1s4 selection](https://us.lxcat.net/data/preselect.php?a=1&b=9049&d=2&t=cs). Paper: [Zatsarinny, Wang and Bartschat, PRA89,022706(2014)](https://doi.org/10.1103/PhysRevA.89.022706), TableI on022706-2; [publisher index source](https://harvest.aps.org/v2/journals/articles/10.1103/PhysRevA.89.022706/fulltext). Direct full text returned401; the author page supplied a bibliographic link, not an acquired PDF. The four transcribed table values and access limitation are preserved separately.

Relative to the paper's theory values, exported upper/lower energies differ by+0.070/−0.170eV, giving a+0.240eV gap difference. These are arithmetic comparisons, not provider-declared corrections. The ground page also contains an older2013 entry with2p5 at13.395eV; do not mix it with2016 metadata or infer the raw first-point generation procedure from it.

![Energy descriptions and ten4p mismatches](../../reports/m2_bsr_energy_alignment_20261028_v0.1.0/energy-alignment.png)

The left plot includes an indexed-paper value, not a visually checked table. The right plot shows source loss minus local separation for ten4p channels, ranging0.11370590–0.16657742eV. State-dependent differences do not support a uniform channel correction. These bars describe metadata, not cross-section uncertainties.

## Method and artifacts

Four original scientific hashes were rechecked: NGFS manifest/raw1s4 file, atomic snapshot and acquired BSR raw file. The official ground page contains67 processes;14 states were selected by process number/date and matched to local parent configuration, shell, jK and J. The saved1s4 page contains28 entries;12 upward channels are locally comparable. Decimal computes displayed closures. A separate stdlib HTMLParser/Fraction path independently verifies all12 energy cycles and selected paper differences.

Zero closure is an observed result, not a new tolerance or evidence that undisplayed energies are identical. No additional cross-section arrays were downloaded or copied into reports.

The [evidence directory](../../reports/m2_bsr_energy_alignment_20261028_v0.1.0) contains12-row energy-comparison.csv, alignment.json with explicit unknowns, six-source sources.json,14-input source-bindings.json, independent verification.json, and Matplotlib PNG/SVG. The PNG was visually inspected.

## Actual checks

Working directory: project root. Python prefix: `& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`; `PYTHONPATH=src`.

Executed arguments:

```text
reports/m2_bsr_energy_alignment_20261028_v0.1.0/build.py
reports/m2_bsr_energy_alignment_20261028_v0.1.0/verify.py
-m ruff check reports/m2_bsr_energy_alignment_20261028_v0.1.0/build.py reports/m2_bsr_energy_alignment_20261028_v0.1.0/verify.py
-m ruff format --check reports/m2_bsr_energy_alignment_20261028_v0.1.0/build.py reports/m2_bsr_energy_alignment_20261028_v0.1.0/verify.py
```

The scripts exclusively create outputs; repeats require a new output version.12 comparisons,14 bindings and independent rational checks passed. Initial Ruff found one102-character line; splitting the string fixed it, and final Ruff/format passed without changing numerical output. Self-review covered source dates, displayed precision, primed-parent labels, rights and null transformation fields.

No product source behavior changed. Pytest, mypy, full suite, CI, averaging, CR and forward calculations were not rerun. The previous3parser tests remain historical evidence, not tests run in this step. Historical project results cited in the updated overview were not all re-executed.

## Remaining work

Provider preprocessing/history and a sanctioned near-threshold transformation remain unconfirmed. The first sample1.771330eV still exceeds the local1.64944538eV onset, and its small offset below the nominal source loss remains unexplained. Displayed closure does not grant scientific approval or change rights/ADR-0007.

This provenance slice is complete. Next obtain a provider energy convention or compatible data covering the local onset. Outbound provider contact requires separate authorization; questions may be drafted but are not sent. Any energy correction/onset model needs an evidence-backed proposal before isolated comparison. No promotion, axis shift, relaxed gate, repeated old integration or commit/push. Recommended model: Sol, high reasoning.
