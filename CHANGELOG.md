# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- `TransferNominal` no longer declares `output_stage_gain`. The current channel
  has no output stage, so its transfer is `k_i = gain * Rf_eff` and the removed
  factor was always unity. The EBIC v1.0 driver declares
  `output_offset_v = None` only; `nominal_transfer` stays present and its values
  are unchanged. The voltmeter readout constant is informational and now
  defaults to unity when no voltmeter stage is bound.

## [0.13.1] - 2026-12-13

### Fixed

- Corrected the `output_stage_gain` declared for the EBIC current driver: the
  `2.455` introduced in 0.9.0 is the voltmeter channel's `k_v`, not an output
  stage of the current channel. The driver now declares
  `output_stage_gain = 1.0`, so the nominal current transfer is
  `k_i = polarity * gain * Rf_eff`. The 0.9.0 note
  `node_gain_comp = 1.985 = 5.03 / 2.455` is historical — `5.03 / 2.455 = 2.049`,
  the measured pair was `4.873 / 2.455 = 1.985`. `FACTORY_OUTPUT_STAGE_GAIN` is
  retained only as the fallback for drivers that bind no output stage.

## [0.13.0] - 2026-12-09

### Removed

- `CalibrationDefaults.bias_dac_scale` is gone. It was a required field with
  no consumer, and after the model rewrite it duplicated `node_gain_bias`
  exactly: the legacy second meaning, a cancellation residual, no longer
  exists. **Breaking:** a consumer that projects the field off the HAL group
  raises `AttributeError` until it stops reading it; plugin 0.11.0 and earlier
  do, so they require this HAL release and their own projection update in the
  same image. One source of truth per constant remains.

## [0.12.0] - 2026-12-09

### Added

- `CalibrationDefaults.v_diff_linear_v` declares the half-width of the
  instrumentation amplifier's linear differential window, in V. It is the
  linear half-width, not the diode conduction threshold: the transfer stops
  tracking the input at the knee, before the back-to-back diode pairs across
  its inputs fully conduct, so it is deliberately declared below the measured
  conduction point. `None` when a driver does not declare it. The EBIC
  v1.0 semantic driver declares `1.0`, a nominal to be re-measured per board.

## [0.11.0] - 2026-12-08

### Changed

- **Breaking:** `CalibrationDefaults` resolves the preamp constants through an
  arbitrary number of `PreampBank` values instead of the four `du_low_z`,
  `du_high_z`, `i_amp_low_z` and `i_amp_high_z` fields. A bank names the
  feedback resistors that share one op-amp channel's offset and bias current;
  the name is opaque to the base library and the assignment is the driver's
  hardware knowledge, so a board with any number of preamp channels describes
  them the same way. The EBIC v1.0 semantic driver groups the relay map's eight
  resistors by channel, and its node constants move to the operator's nominals:
  `v_null_comp = v_null_bias = 2.5`, `node_gain_comp = node_gain_bias = 2.0`.
  `bias_dac_scale` keeps its legacy value for now.

## [0.10.0] - 2026-12-08

### Added

- `InversionCapabilities` extends `Access` with the polarity a board applies by
  default and a `fixed` polarity for hardware whose inversion can be neither
  read nor switched. `CurrentAmplifierCapabilities.invert_output` now uses it.
  The EBIC v1.0 semantic driver declares `fixed=1` because its signal path
  wires the polarity and the board has no inversion relay, so the group is
  advertised rather than left empty.

## [0.9.0] - 2026-12-07

### Added

- `TransferNominal` and `CurrentAmplifierCapabilities.transfer_nominal` declare
  the inputs a factory transfer line is derived from: the output-stage gain and
  the output-stage offset, the latter `None` while it is not characterised. The
  EBIC v1.0 semantic driver declares `output_stage_gain = 2.455` from the
  2026-12-03 bench re-baseline, consistent with
  `node_gain_comp = 1.985 = 5.03 / 2.455`. Drivers that declare no group resolve
  no nominal line.

## [0.8.0] - 2026-12-07

### Added

- `CalibrationDefaults` and `CurrentAmplifierCapabilities.calibration` carry the
  nine board-specific calibration constants (summing-node offsets, amplifier
  input currents, and the compensation/bias node transfer) so a driver declares
  them once instead of a caller hardcoding them. The EBIC v1.0 semantic driver
  publishes the post-STM32-swap re-baseline of 2026-12-03, with
  `node_gain_comp = 1.985` following `k_v = 2.455`.
- The EBIC v1.0 semantic capability object now declares the five verbs the
  board cannot perform explicitly as unsupported rather than leaving them to
  the group defaults. The declaration is behaviourally unchanged.

## [0.7.1] - 2026-12-04

### Fixed

- The lazy Overcurrent probe no longer stays disabled for the life of the
  client after a reconnect. An illegal-data-address response (exception 2) still
  latches register 53 absent, but a transport-level failure followed by a
  successful request now clears that latch, so a device that was reflashed while
  unreachable is probed once more. Device exception responses never count as a
  lost connection, and steady-state reads still produce no bus traffic.
