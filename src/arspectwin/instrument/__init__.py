"""Spectrometer and detector response models."""

from arspectwin.instrument.calibration import (
    PolynomialWavelengthCalibration,
    map_wavelength,
    wavelength_standard_uncertainty,
)
from arspectwin.instrument.config import (
    GeneralSpectrometerConfig,
    LoadedGeneralSpectrometerModel,
    load_general_spectrometer_config,
)
from arspectwin.instrument.detector import (
    DetectorObservation,
    apply_response,
    apply_saturation,
    expected_counts,
    gaussian_ilsf,
    sample_detector,
)
from arspectwin.instrument.experimental import (
    CalibratedInstrumentCompileConfig,
    CalibratedInstrumentContext,
    DetectorElectronicsSnapshot,
    LoadedCalibratedInstrumentCompileConfig,
    LoadedDetectorElectronicsSnapshot,
    compile_calibrated_instrument_context,
    load_calibrated_instrument_compile_config,
    load_detector_electronics_snapshot,
)
from arspectwin.instrument.fast_lines import GaussianLineInstrumentOperator
from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    GeneralSpectrometerObservation,
    build_generic_silicon_oes_model,
    simulate_general_spectrometer,
    variable_pseudo_voigt_ilsf,
)
from arspectwin.instrument.ilsf_accuracy import pseudo_voigt_ilsf_truncated_mass_fraction
from arspectwin.instrument.noise_audit import (
    ConfiguredDetectorNoiseMomentAudit,
    DetectorNoiseMomentAudit,
    DetectorNoiseMomentAuditConfig,
    DetectorNoiseMomentRecord,
    run_detector_noise_moment_audit,
    run_detector_noise_moment_audit_config,
)
from arspectwin.instrument.prediction import (
    CalibratedDetectorPrediction,
    IntrinsicSpectrumLike,
    predict_calibrated_detector_counts,
)
from arspectwin.instrument.throughput import SpectralThroughputAudit

__all__ = [
    "DetectorObservation",
    "DetectorNoiseMomentAudit",
    "DetectorNoiseMomentAuditConfig",
    "DetectorNoiseMomentRecord",
    "ConfiguredDetectorNoiseMomentAudit",
    "DetectorElectronicsSnapshot",
    "CalibratedInstrumentCompileConfig",
    "CalibratedInstrumentContext",
    "CalibratedDetectorPrediction",
    "GeneralSpectrometerModel",
    "GeneralSpectrometerObservation",
    "GeneralSpectrometerConfig",
    "GaussianLineInstrumentOperator",
    "LoadedGeneralSpectrometerModel",
    "LoadedCalibratedInstrumentCompileConfig",
    "LoadedDetectorElectronicsSnapshot",
    "IntrinsicSpectrumLike",
    "PolynomialWavelengthCalibration",
    "SpectralThroughputAudit",
    "apply_response",
    "apply_saturation",
    "build_generic_silicon_oes_model",
    "compile_calibrated_instrument_context",
    "expected_counts",
    "gaussian_ilsf",
    "map_wavelength",
    "load_general_spectrometer_config",
    "load_calibrated_instrument_compile_config",
    "load_detector_electronics_snapshot",
    "predict_calibrated_detector_counts",
    "pseudo_voigt_ilsf_truncated_mass_fraction",
    "sample_detector",
    "run_detector_noise_moment_audit",
    "run_detector_noise_moment_audit_config",
    "simulate_general_spectrometer",
    "variable_pseudo_voigt_ilsf",
    "wavelength_standard_uncertainty",
]
