# Data, literature and dependency rights

Reviewed 2026-12-01. This inventory records local provenance and evidence needed for release. Rights depend on the source, version and proposed use. [中文](DATA_LICENSES.md)

| Source | Local evidence and scope |
|---|---|
| NIST ASD 5.12 | The Ar I manifest records dates, raw/processed hashes and the 650–950 nm filtering rule. It flags redistribution and commercial use for review. Check the specific dataset and referenced material. [Local manifest](../../data/manifests/ar_i_4p4s_650_950_v0.1.0.yaml) · [NIST ASD](https://www.nist.gov/pml/atomic-spectra-database) · [NIST policy](https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications) |
| LXCat Puech Ar | Local hashes and contributor provenance exist. Project settings disallow redistribution and commercial use. [Local manifest](../../data/manifests/lxcat_puech_ar_complete_20260911.yaml) |
| LXCat NGFSRDW Ar | File hashes, dates, processes and theory citations are recorded. Review and threshold validation remain open. Project settings disallow redistribution and commercial use. [Local manifest](../../data/manifests/ar_i_ngfsrdw_stage157_v0.1.0.yaml) · [LXCat redistribution](https://nl.lxcat.net/instructions/redistribution.php) |
| BOLSIG+ and derived rates | Record solver version, contributor data, inputs, outputs and validity bounds. Review solver and data terms separately. [Local policy](lxcat_adapter_policy.md) · [Solver](https://master.lxcat.net/solvers/BOLSIG%2B/index.php) |
| Ochkin and SR430 | Cited technical references. Device specifications, measured calibration and synthetic assumptions have distinct provenance. [Ochkin publisher](https://www.wiley-vch.de/de/fachgebiete/naturwissenschaften/physik-11ph/atom-u-molekuelphysik-11ph9/spectroscopy-of-low-temperature-plasma-978-3-527-40778-1) · [SR430 manual](https://www.thinksrs.com/downloads/pdfs/manuals/SR430m.pdf) |
| Experiment and synthetic outputs | Preserve ownership, permission scope, calibration and preprocessing. Synthetic output rights depend partly on upstream inputs. |

Project metadata identifies a proprietary research prototype. Installed Pydantic, PyYAML, Typer and pytest declare MIT. The NumPy installation declares a compound license expression. SciPy and Matplotlib include their own notices. A release inventory must collect direct, transitive and bundled dependency notices from a locked build, plus code, data, derived models, literature, images, and device-document permissions. [Package metadata](../../pyproject.toml) · [References](references.yaml) · [Data policy](third_party_data.yaml)
