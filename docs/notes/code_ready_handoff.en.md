# Internal code-preparation inventory and lightweight example

Stage150,2026-10-20. [中文版](code_ready_handoff.zh.md).

## 1. Delivery scope

This checkpoint is a local M1 internal-use edition:common entry,lightweight configurations,
runtime record,physical-dependency index and one actual end-to-end result. It is not a
standalone installer or publicly redistributable scientific-data bundle. Unknown atomic
data rights are not relabeled as approved.

No forward,inference or launcher code changes. New configurations and delivery materials
answer where to start,what to edit,where outputs go and which dependencies cannot be omitted,
rather than introducing another parameter scan.

| Layer | Contents | Boundary |
|---|---|---|
| Code | `src/arspectwin/`,`workflows/`,`Run-ArSpecTwin.ps1` | Algorithms remain separate from entry;unchanged here |
| Configuration | Lightweight scenario and entry YAML | Copy to a new version before editing |
| Runtime | Python and installed-distribution snapshot | Observed environment,not installation lock/cross-platform guarantee |
| Physical inputs | Atomic snapshot,line selection,instrument,source grid,parent support | Provenance-bound;two YAMLs alone are insufficient |
| Existing references | Saved scenario and stage148 widths | Read-only baselines,not new results |
| New example | One forward condition,two recovery models,bilingual offline results | Usage rehearsal,not noisy accuracy or new physical validation |

Machine-readable materials:

- [Internal delivery index](../../reports/code_ready_handoff_20261020_v0.1.0/delivery-inventory.json)
- [Runtime snapshot](../../reports/code_ready_handoff_20261020_v0.1.0/environment.snapshot.json)
- [Execution/audit receipt](../../reports/code_ready_handoff_20261020_v0.1.0/execution-receipt.json)

The index binds key entries,configurations,method modules,interfaces and guides. Complete
inherited provenance reuses `source_bindings` in this run's `scenario-pipeline.inputs.json`,
not a second potentially inconsistent scientific-dependency list. README,progress and logs
are mutable indexes,not permanently frozen numerical inputs.

## 2. Minimal usage

View the [Chinese offline index](../../reports/m1_code_ready_light_20261020_v0.1.0/review/index.zh.html)
or [English offline index](../../reports/m1_code_ready_light_20261020_v0.1.0/review/index.en.html)
without starting computation. Inspect its saved status/integrity:

```powershell
./Run-ArSpecTwin.ps1 -Action status -OutputDirectory reports/m1_code_ready_light_20261020_v0.1.0
```

For your own execution,copy/edit configurations and choose a nonexistent output directory:

```powershell
./Run-ArSpecTwin.ps1 -Config configs/simulate/ar_i_m1_code_ready_light_entry_stage150_v0.1.0.yaml
./Run-ArSpecTwin.ps1 -Action execute -Config configs/simulate/ar_i_m1_code_ready_light_entry_stage150_v0.1.0.yaml -OutputDirectory reports/my_light_run
./Run-ArSpecTwin.ps1 -Action status -OutputDirectory reports/my_light_run
```

Default check still validates the bound historical scenario/dual-width references;it does
not establish that the lightweight run occurred. Query the new OutputDirectory explicitly.
The delivered example directory is already claimed and must not execute again. PowerShell
relative arguments are project-relative;direct Python arguments are caller-relative.

## 3. Physical assumptions and budget

The [scenario configuration](../../configs/simulate/ar_i_m1_code_ready_light_stage150_v0.1.0.yaml)
keeps one point from the executed scenario:M1 excitation temperature15500 K,total model
upper-level column1.05×10¹⁰ m⁻²,LOS velocity sigma8500 m/s,source background30000
W·m⁻²·sr⁻¹·m⁻¹,response tilt0.04 and background slope0.1. These are declared synthetic
assumptions. Excitation temperature is not electron temperature;upper-state column is not
electron density.

Inherited instrument:fixed0.10 nm Gaussian ILSF,4096 native pixels,existing air-wavelength/
local constant-index convention. Nominal200–1100 nm instrument,selected Ar I lines and
fit window650–950 nm,not a complete all-species OES library. Lines and declared continuum
are propagated;this differs from stage148's line-only dual-width problem.

```mermaid
flowchart LR
    A[Light configuration and exact provenance] --> B[CPU mean versus fast model]
    B --> C[One exposure policy]
    C --> D[One off mean No random sampling]
    D --> E[Constant wavelength Three starts]
    D --> F[Constant velocity Three starts]
    E --> G[Two selected endpoint CPU checks]
    F --> G
    G --> H[Native spectra Figures CSV Bilingual HTML]
```

One policy requests the strongest net fitted pixel at least40000 counts while retaining
full-well and engineering noise-margin constraints. Candidates:0.05/0.1/0.2/0.3/0.4/0.5/1.0 s.
Selected exposure is not supplied as the answer.

`noisy_replicates: 0` means no random noise generation. `noise_mode: shot_read` and seed
remain required schema fields,not evidence of noise draws. Off observations still use fixed
synthetic development weights,not empirical random variance of noiseless data.

| Item | Declared ceiling |
|---|---:|
| Source conditions / off observations | 1 / 1 |
| Model branches / starts | 2 / 6 |
| Source CPU / selected endpoint CPU | 1 / 2 |
| Total CPU | 3 |
| Optimization-forward calls | 2400 |
| Random noise draws | 0 |

Original three starts and120 function evaluations/400 actual forwards per start remain.
No reduced CPU fidelity,looser tolerances or changed support to speed the example. Lightweight
means fewer conditions/observations,not a different operator.

## 4. Editing and management

The [entry configuration](../../configs/simulate/ar_i_m1_code_ready_light_entry_stage150_v0.1.0.yaml)
binds paths/identities;the scenario YAML contains physics. Keeping both together makes
relative paths straightforward. Copy into new versions,change scenario ID/parameters and
record the edited scenario SHA-256 in the entry. See the [operating guide](code_ready_guide.en.md)
for units and commands.

Do not edit used configurations,parent manifests or outputs and then overwrite hashes.
New configuration versions and future indexes may change;executed inputs/results retain
their original records. Failures,boundaries and inconsistent starts stay visible,not removed
to make remaining fits appear wholly successful.

## 5. Handoff and migration boundaries

```text
Current workspace
├─ src/ + workflows/ + Run-ArSpecTwin.ps1     Code and entry
├─ configs/simulate/*light*stage150*.yaml    Two lightweight configurations
├─ data/ + inherited parent context         Local scientific dependencies and rights
├─ reports/m1_code_ready_light_.../          Non-overwritable new result
├─ reports/code_ready_handoff_.../          Inventory,runtime,separate audit
└─ docs/code_ready_handoff.zh.md / .en.md    Paired guides
```

The runtime snapshot records local Python/platform/distribution names and versions,not
access tokens. It installs nothing and does not resolve all cross-platform binaries,
download origins or dependency hashes. It is not a reproducible installation lock.

Code,configuration,atomic inputs and outputs are distinct layers:a code wheel excludes
complete scientific data,and code/two YAMLs alone cannot recreate this example. Retain the
workspace's provenance directories and parent context. No new ZIP,virtual-environment
copy,directory move or publication. Another machine still needs separate runtime and
legitimate input acquisition. Atomic `license_status: unknown` remains unchanged.

Experiments retain the independent [intake protocol](experimental_data_intake.md),
[manifest/header templates](../../configs/experiments/README.md) and context adapters. Do not
relabel experimental files as simulation packets;this delivery does not change that boundary.

## 6. Actual rehearsal

One actual unified-PowerShell execution finished `completed`;no failed run was replaced by
another directory.139.685 seconds including checks,computation,storage and figures,not a
speed benchmark. Actual:1 backend,1 source CPU,1 fast source comparison,1 mean scaling,
329 optimization forwards,2 endpoint CPU checks,0 random draws and0 training. Lightweight
means fewer conditions/calls,not a wall-clock guarantee across machines.

Exposure selection chose0.4 s:peak net expectation42756.28 counts,with engineering margin
43376.72 counts below the80%-full-well limit52428.4096 native pixels,1365 fitted. The actual
inherited CPU source grid has360001 points from the parent context,not a substituted count
read directly from the preview YAML.

Both branches converged in the interior,all6 starts converged,no boundaries/start disagreement:

| Model | Recovered excitation temperature (K) | Recovered width | Fixed-weight objective |
|---|---:|---|---:|
| Constant wavelength | 15496.98817 | Wavelength sigma2.2534988×10⁻¹¹ m | 11.73447368 |
| Constant velocity | 15500.01607 | Velocity sigma8508.61590 m/s | 4.8124571×10⁻⁵ |

Third parameters have different units and cannot be directly subtracted. The approximately
8.616 m/s velocity reference offset is a saved noiseless model-internal comparison,not
experimental accuracy. No further discrepancy-source decomposition,confidence intervals
or general reliability claim. Objective differences are not model probabilities.

Source CPU/fast relative L2 difference7.24140×10⁻⁵,active maximum7.38893×10⁻⁴;two endpoint
maxima7.31410×10⁻⁵/7.38459×10⁻⁴ pass inherited0.001/0.007 thresholds. No relaxation.
Saved12 SI parameter rows,6 starts,1 paired-cost row,1 exposure-plan row and3 PNG/SVG sets
are linked from the offline index.

![Native pixel spectrum](../../reports/m1_code_ready_light_20261020_v0.1.0/review/native-spectra.png)

Left:native200–1100 nm counts.Right:native steps near811 nm,not continuous intrinsic
profiles or higher resolution. Other figures show paired fits/residuals and post-fit
synthetic differences. The generic template retains an ideal/noisy notice,but this example
contains only off observations,no noisy samples.

## 7. Checks and overall position

18 entry contracts rerun and passed.No production code changes,new numerical algorithm tests
or full-suite claim. Read-only configuration review checked units,support,exact identities,
budgets and path protection. The handoff guides/machine index were not part of that peer
review;their contents were checked against saved files and this step's records.

Saved audit passed25 artifacts,694 declared sources and21 array fields.All six packet fields
exactly match the result archive,counts nonnegative,predictions/weighted residuals/objectives
consistent and off-mask NaNs retained.Three NPZ opens,no forward/fit replay.Three PNGs
directly viewed without redraw.51 protected historical files retain their bytes.No rewrites
of old scientific inventories or migration index.

The code-preparation edition now has a usable internal checkpoint:common entry,lightweight
configurations,actual viewable outputs,runtime record and dependency boundaries.This is
not annual-plan completion or physically validated M2.Next return to M2 forward modeling:
audit rate processes/physical inputs and select a minimal closed population-to-spectrum
case,instead of more launchers or repeated width/sampling scans.
