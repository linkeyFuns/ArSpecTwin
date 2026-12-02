# Experimental intake configuration

`EXP-AR-v1.0.0` defines the first real-data intake boundary. It does not provide or imply any
measurement or calibration values. Copy the skeleton below only after the referenced files exist,
then replace every placeholder with the exact acquisition identity and SHA-256.

All referenced CSV paths are POSIX-style paths relative to one explicitly supplied data root.
The validator reads them without modifying them. A successful machine check produces
`ready_for_human_review`; only an explicit, identified human decision with all four checks can
produce `approved`.

```yaml
schema_version: "1.0.0"
intake_id: <unique intake ID>
experiment_protocol_id: EXP-AR-v1.0.0
instrument_id: <instrument asset or serial ID>
files:
  - file_id: <sample spectrum file ID>
    role: sample_spectrum
    relative_path: <path below the supplied data root>.csv
    sha256: sha256:<64 lowercase hexadecimal characters>
    source_name: <instrument/export source>
    source_version: <instrument firmware or export software version>
    access_date: <YYYY-MM-DD>
    license_status: <reviewed|restricted|unknown>
    columns: [pixel_index, counts]
    units: {pixel_index: dimensionless, counts: count}
  - file_id: <matched dark spectrum file ID>
    role: dark_spectrum
    relative_path: <path>.csv
    sha256: sha256:<hash>
    source_name: <source>
    source_version: <version>
    access_date: <YYYY-MM-DD>
    license_status: <reviewed|restricted|unknown>
    columns: [pixel_index, counts]
    units: {pixel_index: dimensionless, counts: count}
  - file_id: <wavelength calibration file ID>
    role: wavelength_calibration
    relative_path: <path>.csv
    sha256: sha256:<hash>
    source_name: <lamp/reference and export source>
    source_version: <reference/version>
    access_date: <YYYY-MM-DD>
    license_status: <reviewed|restricted|unknown>
    columns: [pixel_index, wavelength_m, wavelength_standard_uncertainty_m]
    units: {pixel_index: dimensionless, wavelength_m: m, wavelength_standard_uncertainty_m: m}
  - file_id: <ILSF calibration file ID>
    role: ilsf_calibration
    relative_path: <path>.csv
    sha256: sha256:<hash>
    source_name: <source>
    source_version: <version>
    access_date: <YYYY-MM-DD>
    license_status: <reviewed|restricted|unknown>
    columns: [wavelength_m, ilsf_fwhm_m, ilsf_lorentz_fraction]
    units: {wavelength_m: m, ilsf_fwhm_m: m, ilsf_lorentz_fraction: dimensionless}
  - file_id: <relative-response file ID>
    role: relative_response_calibration
    relative_path: <path>.csv
    sha256: sha256:<hash>
    source_name: <source>
    source_version: <version>
    access_date: <YYYY-MM-DD>
    license_status: <reviewed|restricted|unknown>
    columns: [wavelength_m, relative_response, relative_standard_uncertainty]
    units: {wavelength_m: m, relative_response: dimensionless, relative_standard_uncertainty: dimensionless}
calibration_bundles:
  - calibration_id: <calibration ID>
    wavelength_file_id: <wavelength calibration file ID>
    ilsf_file_id: <ILSF calibration file ID>
    relative_response_file_id: <relative-response file ID>
    wavelength_medium: <air|vacuum>
measurements:
  - measurement_id: <measurement ID>
    condition_id: <condition ID>
    replicate_id: <replicate ID>
    acquired_at: <ISO-8601 timestamp with timezone>
    dataset_role: <development|validation|blind_test>
    spectrum_file_id: <sample spectrum file ID>
    dark_file_id: <matched dark spectrum file ID>
    detector_mask_file_id: null
    calibration_id: <calibration ID>
    pressure_Pa: <measured pressure in Pa>
    exposure_s: <exposure in s>
    quality_flags: []
human_review:
  status: pending
  reviewer: null
  reviewed_at: null
  checks:
    line_selection_reviewed: false
    calibration_provenance_reviewed: false
    experimental_conditions_reviewed: false
    data_rights_reviewed: false
  notes: []
```

Header-only CSV templates are in [`templates`](./templates). They intentionally contain no rows
and therefore are not valid experimental inputs until populated from actual exports.

`generic_oes_calibration_acquisition_request_v0.1.0.yaml` binds the empty calibration-acquisition
contract to the exact generic spectrometer assumption file. Generate its immutable request bundle
with `arspec instrument prepare-calibration-request`; the result remains blocked and contains no
calibration value.

`generic_oes_preprocessing_interface_v0.1.0.yaml` freezes the initial downstream software policy:
matched dark subtraction is enabled, negative corrected counts are retained rather than clipped,
and count variance is unavailable. This is an interface configuration, not detector calibration;
weighted inference remains unavailable until a reviewed `CountVarianceProvider` is supplied.
