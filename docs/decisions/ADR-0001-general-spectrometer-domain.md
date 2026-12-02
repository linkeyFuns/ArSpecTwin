# ADR-0001: Configurable general OES spectrometer domain

- Status: accepted
- Date: 2026-09-11

## Context

No specific spectrometer has been selected. The software must simulate a broad class of array
spectrometers used for optical-emission spectroscopy without presenting nominal assumptions as a
real calibration.

NIST ASD supplies wavelength, level, and transition-probability records and requires an explicit
wavelength-medium convention. Manufacturer sensor documentation shows that silicon spectrometer
arrays can span approximately the UV-to-near-IR region, while actual usable range and sensitivity
remain instrument dependent.

## Decision

1. The model supports any explicitly configured monotonic pixel grid.
2. The convenience geometry defaults to 200–1100 nm and 2048 pixels.
3. The recommended Ar I study window is configured separately and is not hard-coded into physics.
4. ILSF width and mixture, response, exposure, conversion, dark rate, read noise, nonlinearity,
   full well, ADC depth, bad pixels, and cosmic rays are explicit model inputs.
5. No nominal setting is described as measured calibration or used for an accuracy claim.

## Sources

- [NIST Atomic Spectra Database](https://www.nist.gov/pml/atomic-spectra-database), version 5.12,
  accessed 2026-09-11.
- [NIST ASD spectral-lines help](https://physics.nist.gov/PhysRefData/ASD/Html/lineshelp.html),
  accessed 2026-09-11.
- [Hamamatsu image sensors for spectrometers](https://www.hamamatsu.com/content/dam/hamamatsu-photonics/sites/documents/99_SALES_LIBRARY/ssd/imagesensor_for_spectrometer_kmpd0010e.pdf),
  catalog KMPD0010E18, accessed 2026-09-11.

## Consequences

Synthetic studies can cover common OES configurations, but every comparison with experimental data
must replace nominal inputs with a versioned calibration record.

