# Candidate sources for six stepwise excitation gaps

## Finding

The most specific candidate found is the 1999 measurement by Boffard et al. for **1s3→2p4**. In the frozen project snapshot the 794.8176 nm transition joins `ar-i-level-425fa95d1c20` to `ar-i-level-a52e1ac2be18`; the paper's Table I labels the approximately 794.8 nm emission as 2p4→1s3, matching the missing-channel states. Table II reports discrete low-energy values for 1s3→2p4, but these are **apparent cross sections**, including direct excitation and cascades. They cannot be substituted directly for the model's direct electron-impact cross section. Calibration uncertainty and discrepancies with other work are also discussed; a licensed raw numerical table covering the full integration range was not obtained. This remains a validation candidate, not an adopted rate source. [Boffard et al., Phys. Rev. A 59, 2749 (1999)](https://doi.org/10.1103/PhysRevA.59.2749), [publisher full text](https://harvest.aps.org/v2/journals/articles/10.1103/PhysRevA.59.2749/fulltext).

## Local energy differences

Differences below are upper minus lower energies from the frozen atomic snapshot, in eV, not verified thresholds of external files. IDs are suffixes; J is total angular momentum.

| Lower suffix / J | Upper suffix / J | Local difference / eV | Gap |
|---|---|---:|---|
| f4ac4537279e / 1 | cb6d4c21a2b3 / 0 | 1.64944538 | missing threshold interval |
| f4ac4537279e / 1 | 425fa95d1c20 / 1 | 1.65904630 | missing threshold interval |
| a52e1ac2be18 / 0 | 3f8779a39e95 / 3 | 1.35255532 | absent from export |
| a52e1ac2be18 / 0 | 295e2b16bff3 / 2 | 1.44861731 | missing threshold interval |
| a52e1ac2be18 / 0 | 425fa95d1c20 / 1 | 1.55947863 | missing threshold interval |
| 47becb4d3762 / 1 | bf86116793fc / 1 | 1.07894414 | missing threshold interval |

Boffard et al. describe J=0 metastable excitation to J=2 or 3 as nondipole-like in their comparison. This is qualitative context, not a justification for setting either collision cross section to zero or a quantified error bound for this model.

## BSR boundary

The [2014 BSR-500 paper](https://doi.org/10.1103/PhysRevA.89.022706) discusses state-resolved argon electron collisions, but its shown 4p excitation figures concern ground-state initial conditions and do not by themselves establish numerical coverage of the six excited-initial-state channels. An [earlier project diagnosis](m2_bsr_energy_alignment.en.md) found a mismatch between the selected LXCat BSR energy definitions and the local snapshot. The LXCat selection URL redirected to a data-type selection page during this search, so target-channel availability was not confirmed.

Next obtain and assess the 1s3→2p4 measurement's raw values, cascade estimate and usage terms, and seek BSR provider clarification of initial/final states, energy axis and thresholds. Only then assess near-threshold and high-energy integration coverage. No automatic energy shift, peak-value substitution or zero filling is justified. This step read primary literature and database pages and checked six local energy differences and one transition pair; no cross sections were downloaded, rates averaged, populations solved, spectra propagated or automated tests run.
