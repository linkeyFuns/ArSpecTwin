# ADR-0010: generic OES calibration acquisition contract

- Status: accepted for acquisition planning; measurements missing
- Date: 2026-09-15

## Context

The general-purpose spectrometer model covers a configurable 200–1100 nm geometry, wavelength-
dependent ILSF and response, dark/read noise, nonlinearity, saturation, bad pixels, and cosmic rays.
Its checked-in values are simulation assumptions, not measurements. Experimental use therefore
needs a traceable handoff that cannot accidentally promote those assumptions into calibration.

## Decision

ArSpecTwin generates a content-hashed, three-file calibration-acquisition request bound to the exact
generic instrument configuration. The request freezes five empty SI table contracts: wavelength
calibration, ILSF, relative response, matched dark spectrum, and detector mask. It also lists the
required acquisition/provenance metadata and seven pending human acceptance checks.

The companion workbook is a data-entry aid. Its machine-data sheets use the exact headers already
enforced by `EXP-AR-v1.0.0`; cells are intentionally blank and must not be interpreted as zero. The
workbook does not fit calibration curves, choose acceptance thresholds, or claim that a calibration
has passed.

## Consequences

- The generic instrument supplies target geometry only and remains visibly distinct from a
  calibrated asset.
- No atomic, calibration, or experimental value is created by the software request.
- Completed exports can enter the existing strict intake validator without column translation.
- Source, version, access date, content hash, rights, settings, and geometry are required before
  scientific review.
- Failed or incomplete acquisitions must retain explicit status and reason outside machine tables.
- Experimental comparison remains blocked until machine validation and identified human approval.
