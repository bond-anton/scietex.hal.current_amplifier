"""Tests for the capability model."""

import math
from dataclasses import FrozenInstanceError, fields

import pytest

try:
    from src.scietex.hal.current_amplifier.base.capabilities import (
        Access,
        BandwidthCapabilities,
        BiasCompensationSource,
        BoostCapabilities,
        CalibrationDefaults,
        CompensationCapabilities,
        CurrentAmplifierCapabilities,
        DcBiasCapabilities,
        FilterCapabilities,
        FilterType,
        IndicationCapabilities,
        InversionCapabilities,
        OutputVoltageCapabilities,
        PreampBank,
        PreampCapabilities,
        SelectableCapabilities,
    )
except ModuleNotFoundError:
    from scietex.hal.current_amplifier.base.capabilities import (
        Access,
        BandwidthCapabilities,
        BiasCompensationSource,
        BoostCapabilities,
        CalibrationDefaults,
        CompensationCapabilities,
        CurrentAmplifierCapabilities,
        DcBiasCapabilities,
        FilterCapabilities,
        FilterType,
        IndicationCapabilities,
        InversionCapabilities,
        OutputVoltageCapabilities,
        PreampBank,
        PreampCapabilities,
        SelectableCapabilities,
    )


def _with_known_geometry(min_v, max_v):
    """Return capabilities carrying an output range and a known preamp ceiling."""
    return CurrentAmplifierCapabilities(
        preamp=PreampCapabilities(max_output_v=5.0),
        output_voltage=OutputVoltageCapabilities(min_v=min_v, max_v=max_v),
    )


def test_defaults_advertise_nothing():
    """Every capability group defaults to unsupported with no enumerated options."""
    capabilities = CurrentAmplifierCapabilities()

    assert capabilities.preamp.feedback_resistor.access == Access(False, False)
    assert capabilities.preamp.max_output_v is None
    assert capabilities.boost.gain.access == Access(False, False)
    assert capabilities.output_voltage.min_v is None
    assert capabilities.output_voltage.max_v is None
    assert capabilities.dc_bias.enabled == Access(False, False)
    assert capabilities.dc_bias.level == Access(False, False)
    assert capabilities.bandwidth.access == Access(False, False)
    assert capabilities.bandwidth.fixed_hz is None
    assert capabilities.filters.enabled == Access(False, False)
    assert capabilities.filters.cutoff == Access(False, False)
    assert capabilities.input_overcurrent.present is False
    assert capabilities.input_overcurrent.read is False
    assert capabilities.output_overload.read is False
    assert capabilities.input_compensation.enabled == Access(False, False)
    assert capabilities.input_compensation.level == Access(False, False)
    assert capabilities.bias_compensation_source.access == Access(False, False)
    assert capabilities.bias_compensation_source.options == ()
    assert capabilities.invert_output == InversionCapabilities()
    assert capabilities.bandwidth.options == ()
    assert capabilities.filters.types == ()
    assert bool(capabilities.bias_compensation_source) is False


def test_boost_default_gain_is_unity_on_a_fresh_instance():
    """A continuously settable boost stage still reports the power-on gain."""
    boost = BoostCapabilities(gain=SelectableCapabilities(access=Access(write=True)))

    assert boost.default_gain == 1.0
    assert boost.gain.options == ()
    assert bool(boost.gain) is True


def test_boost_default_gain_is_overridable():
    """A device whose reset gain is not unity can say so."""
    boost = BoostCapabilities(
        gain=SelectableCapabilities(access=Access(read=True), options=(2.0,)),
        default_gain=2.0,
    )

    assert boost.default_gain == 2.0


def test_output_voltage_limits_default_to_unknown():
    """An undeclared output voltage range is unknown in both directions."""
    output = OutputVoltageCapabilities()

    assert output.min_v is None
    assert output.max_v is None


@pytest.mark.parametrize(
    ("access", "expected"),
    [
        (Access(False, False), False),
        (Access(read=True), True),
        (Access(write=True), True),
    ],
)
def test_access_bool_reflects_either_direction(access, expected):
    """An access is truthy when at least one direction is available."""
    assert bool(access) is expected


@pytest.mark.parametrize(
    ("inversion", "expected"),
    [
        (InversionCapabilities(), False),
        (InversionCapabilities(fixed=1), True),
        (InversionCapabilities(read=True), True),
    ],
    ids=["unsupported", "fixed", "readable"],
)
def test_inversion_bool_tracks_access_or_fixed_polarity(inversion, expected):
    """A fixed polarity is supported even when it cannot be read or written."""
    assert bool(inversion) is expected


@pytest.mark.parametrize(
    "kwargs",
    [{"fixed": 1, "read": True}, {"fixed": 1, "write": True}],
    ids=["readable", "writable"],
)
def test_inversion_rejects_fixed_with_an_access_bit(kwargs):
    """A polarity cannot be both fixed and switchable."""
    with pytest.raises(ValueError, match="fixed"):
        InversionCapabilities(**kwargs)


def test_selectable_capabilities_bool_tracks_access_not_options():
    """A selectable setting is supported even when its domain is not enumerated."""
    assert bool(SelectableCapabilities()) is False
    assert bool(SelectableCapabilities(access=Access(read=True), options=())) is True


def test_selectable_capabilities_preserve_options():
    """Options keep their device order and exact values."""
    options = (1e-9, 0.1, 1234.5678)
    capabilities = SelectableCapabilities(access=Access(read=True), options=options)

    assert capabilities.options == options
    assert capabilities.options[0] == 1e-9
    assert capabilities.options[-1] == 1234.5678


@pytest.mark.parametrize(
    "instance",
    [
        Access(read=True, write=True),
        InversionCapabilities(write=True),
        SelectableCapabilities(access=Access(read=True), options=(1.0, 2.0)),
        BandwidthCapabilities(access=Access(read=True, write=True), options=(1e3, 1e4)),
        PreampCapabilities(),
        BoostCapabilities(gain=SelectableCapabilities(access=Access(read=True))),
        OutputVoltageCapabilities(min_v=-5.0, max_v=5.0),
        DcBiasCapabilities(),
        FilterCapabilities(),
        IndicationCapabilities(present=True, read=True),
        CompensationCapabilities(),
        CurrentAmplifierCapabilities(),
    ],
    ids=[
        "access",
        "inversion",
        "selectable",
        "bandwidth",
        "preamp",
        "boost",
        "output_voltage",
        "dc_bias",
        "filters",
        "indication",
        "compensation",
        "current_amplifier",
    ],
)
def test_capability_dataclasses_are_frozen(instance):
    """A capability value is immutable once constructed."""
    field_name = fields(instance)[0].name

    with pytest.raises(FrozenInstanceError):
        setattr(instance, field_name, None)


def test_filter_type_is_a_string_enum():
    """The filter member value is the wire spelling a driver sends."""
    assert FilterType.LOW_PASS == "low_pass"
    assert isinstance(FilterType.LOW_PASS, str)


def test_bias_compensation_source_is_a_string_enum():
    """The source member value is the wire spelling a driver sends."""
    assert BiasCompensationSource.MANUAL == "manual"
    assert BiasCompensationSource.DAC == "dac"
    assert isinstance(BiasCompensationSource.MANUAL, str)
    assert [source.value for source in BiasCompensationSource] == ["dac", "manual"]


def test_bias_compensation_source_group_is_selectable():
    """A device can advertise a read-write source selector with its options."""
    group = SelectableCapabilities(
        access=Access(read=True, write=True),
        options=(BiasCompensationSource.MANUAL, BiasCompensationSource.DAC),
    )
    capabilities = CurrentAmplifierCapabilities(bias_compensation_source=group)

    assert bool(capabilities.bias_compensation_source) is True
    assert capabilities.bias_compensation_source.options == (
        BiasCompensationSource.MANUAL,
        BiasCompensationSource.DAC,
    )


def test_total_transconductance_multiplies_feedback_by_boost():
    """The whole-amplifier transconductance is the resistor times the boost."""
    assert CurrentAmplifierCapabilities().total_transconductance(1e7, 10) == 1e8


def test_total_transconductance_defaults_to_unity_boost():
    """An omitted boost gain is unity, not zero."""
    assert CurrentAmplifierCapabilities().total_transconductance(1e7) == 1e7


@pytest.mark.parametrize("feedback_resistor_ohm", [0.0, -1.0])
def test_total_transconductance_rejects_non_positive_resistance(feedback_resistor_ohm):
    """A non-positive feedback resistor cannot define a transimpedance."""
    with pytest.raises(ValueError, match="feedback resistor"):
        CurrentAmplifierCapabilities().total_transconductance(feedback_resistor_ohm)


def test_max_output_swing_takes_the_smaller_magnitude():
    """An asymmetric range allows only the excursion both rails permit."""
    assert _with_known_geometry(-5.0, 10.0).max_output_swing_v() == 5.0


@pytest.mark.parametrize(
    ("min_v", "max_v"),
    [(None, 10.0), (-5.0, None), (None, None)],
    ids=["no-min", "no-max", "no-limits"],
)
def test_max_output_swing_is_unknown_when_a_limit_is_missing(min_v, max_v):
    """A missing limit makes the symmetric excursion unknown, not unbounded."""
    assert _with_known_geometry(min_v, max_v).max_output_swing_v() is None


def test_zero_boost_is_limited_by_the_preamp():
    """A non-amplifying boost leaves the preamp ceiling as the only limit."""
    preamp = PreampCapabilities(max_output_v=5.0)

    assert preamp.output_ceiling_v(0.0, 10.0) == 5.0


def test_preamp_has_no_range_member():
    """The preamp exposes only the resistor and the static clip ceiling."""
    names = {field.name for field in fields(PreampCapabilities)}

    assert names == {"feedback_resistor", "max_output_v"}
    assert not hasattr(PreampCapabilities(), "range")


@pytest.mark.parametrize(
    ("boost_gain", "expected"),
    [(1.0, 5.0), (3.0, 10 / 3), (10.0, 1.0), (30.0, 10 / 30)],
)
def test_output_ceiling_binds_at_the_preamp_at_unity_gain(boost_gain, expected):
    """The smaller of the preamp ceiling and the amplifier swing / gain wins."""
    preamp = PreampCapabilities(max_output_v=5.0)

    assert preamp.output_ceiling_v(boost_gain, 10.0) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("feedback_resistor_ohm", "boost_gain", "expected"),
    [(1e6, 1.0, 5e-6), (1e6, 10.0, 1e-6)],
)
def test_input_current_range_uses_the_preamp_ceiling(
    feedback_resistor_ohm, boost_gain, expected
):
    """The preamp ceiling bounds the range, not the wider booster swing."""
    preamp = PreampCapabilities(max_output_v=5.0)

    result = preamp.input_current_range_a(feedback_resistor_ohm, boost_gain, 10.0)

    assert result == pytest.approx(expected)


def test_input_current_range_is_unknown_without_the_preamp_ceiling():
    """An unset preamp ceiling makes the range unknown."""
    preamp = PreampCapabilities()

    assert preamp.input_current_range_a(1e6, 1.0, 10.0) is None


def test_preamp_limited_current_ignores_the_booster():
    """The preamp-only ceiling divides its clip point by the resistor."""
    preamp = PreampCapabilities(max_output_v=5.0)

    assert preamp.preamp_limited_current_a(1e6) == pytest.approx(5e-6)


def test_preamp_rejects_non_positive_geometry():
    """A non-positive ceiling, resistor, gain or swing is rejected."""
    with pytest.raises(ValueError, match="max output voltage"):
        PreampCapabilities(max_output_v=0.0)
    with pytest.raises(ValueError, match="max output voltage"):
        PreampCapabilities(max_output_v=-5.0)

    preamp = PreampCapabilities(max_output_v=5.0)
    with pytest.raises(ValueError, match="feedback resistor"):
        preamp.preamp_limited_current_a(0.0)
    with pytest.raises(ValueError, match="boost gain"):
        preamp.output_ceiling_v(-1.0, 10.0)
    with pytest.raises(ValueError, match="swing"):
        preamp.output_ceiling_v(1.0, -10.0)


@pytest.mark.parametrize(
    ("bandwidth", "expected_bool", "expected_options", "expected_fixed"),
    [
        (
            BandwidthCapabilities(
                access=Access(read=True, write=True), options=(1e3, 1e4)
            ),
            True,
            (1e3, 1e4),
            None,
        ),
        (BandwidthCapabilities(access=Access(read=True, write=True)), True, (), None),
        (BandwidthCapabilities(fixed_hz=1e4), False, (), 1e4),
        (BandwidthCapabilities(), False, (), None),
    ],
    ids=[
        "selectable-enumerated",
        "selectable-continuous",
        "fixed-known",
        "fixed-unknown",
    ],
)
def test_bandwidth_four_legitimate_states(
    bandwidth, expected_bool, expected_options, expected_fixed
):
    """The four states differ in truthiness, domain and fixed value."""
    assert bool(bandwidth) is expected_bool
    assert bandwidth.options == expected_options
    assert bandwidth.fixed_hz == expected_fixed


def test_bandwidth_rejects_fixed_with_write_access():
    """A value fixed by the analog design cannot also be written."""
    with pytest.raises(ValueError, match="write"):
        BandwidthCapabilities(access=Access(write=True), fixed_hz=1e4)


def test_bandwidth_rejects_fixed_with_options():
    """A fixed bandwidth cannot also enumerate a selectable domain."""
    with pytest.raises(ValueError, match="options"):
        BandwidthCapabilities(fixed_hz=1e4, options=(1e3,))


def test_bandwidth_rejects_read_only_without_domain_or_fixed():
    """A read-only bandwidth must say what domain it reads."""
    with pytest.raises(ValueError, match="read-only"):
        BandwidthCapabilities(access=Access(read=True))


def test_bandwidth_rejects_options_without_access():
    """An enumerated domain that cannot be read or written is meaningless."""
    with pytest.raises(ValueError, match="options"):
        BandwidthCapabilities(options=(1e3,))


@pytest.mark.parametrize("fixed_hz", [0.0, -1.0])
def test_bandwidth_rejects_non_positive_fixed_hz(fixed_hz):
    """A fixed bandwidth must be a positive frequency."""
    with pytest.raises(ValueError, match="fixed bandwidth"):
        BandwidthCapabilities(fixed_hz=fixed_hz)


def test_bandwidth_is_not_a_selectable_capability():
    """The dedicated bandwidth type is deliberately not a selectable setting."""
    assert not isinstance(BandwidthCapabilities(), SelectableCapabilities)


def test_indication_read_requires_presence():
    """A signal cannot be readable without existing."""
    with pytest.raises(ValueError, match="present"):
        IndicationCapabilities(present=False, read=True)


def test_indication_bool_tracks_presence():
    """Truthiness answers whether the signal exists, not whether it is readable."""
    assert bool(IndicationCapabilities(present=True)) is True
    assert bool(IndicationCapabilities(present=True, read=True)) is True
    assert bool(IndicationCapabilities()) is False


def test_indication_distinguishes_the_four_combinations():
    """Presence and observability are independent except for the invalid state."""
    absent = IndicationCapabilities()
    present_unobservable = IndicationCapabilities(present=True)
    present_observable = IndicationCapabilities(present=True, read=True)

    assert (absent.present, absent.read) == (False, False)
    assert (present_unobservable.present, present_unobservable.read) == (True, False)
    assert (present_observable.present, present_observable.read) == (True, True)
    with pytest.raises(ValueError):
        IndicationCapabilities(present=False, read=True)


_NOMINALS = {
    "node_gain_comp": 2.0,
    "node_gain_bias": 2.0,
    "v_null_comp": 2.5,
    "v_null_bias": 2.5,
}


def _bank(name="alpha", rf_ohms=(1e3, 1e4), du_v=0.002, i_amp_a=-1e-9):
    """Return one preamp bank, with every field overridable per test."""
    return PreampBank(name=name, rf_ohms=rf_ohms, du_v=du_v, i_amp_a=i_amp_a)


def _calibration(**overrides):
    """Return calibration defaults carrying the nominal scalars and no banks."""
    return CalibrationDefaults(banks=(), **{**_NOMINALS, **overrides})


def test_calibration_banks_are_arbitrary_in_number():
    """Three channels are as valid as one or two; no bank count is special."""
    banks = (
        _bank("alpha", (1e3,)),
        _bank("beta", (1e4,)),
        _bank("gamma", (1e5,)),
    )

    assert CalibrationDefaults(banks=banks, **_NOMINALS).banks == banks


def test_calibration_accepts_no_banks_as_the_unmeasured_state():
    """An unmeasured board declares no bank instead of failing."""
    assert _calibration().banks == ()


def test_calibration_declares_the_node_constants_and_the_linear_window():
    """Four node constants, the bank tuple and the optional window read back."""
    banks = (_bank("alpha", (1e3, 1e4)),)

    calibration = CalibrationDefaults(
        banks=banks,
        node_gain_comp=1.985,
        node_gain_bias=2.0,
        v_null_comp=2.5,
        v_null_bias=2.4,
        v_diff_linear_v=0.8,
    )

    assert calibration.banks == banks
    assert calibration.node_gain_comp == 1.985
    assert calibration.node_gain_bias == 2.0
    assert calibration.v_null_comp == 2.5
    assert calibration.v_null_bias == 2.4
    assert calibration.v_diff_linear_v == 0.8
    assert [field.name for field in fields(CalibrationDefaults)] == [
        "banks",
        "node_gain_comp",
        "node_gain_bias",
        "v_null_comp",
        "v_null_bias",
        "v_diff_linear_v",
    ]


def test_calibration_rejects_a_resistor_claimed_by_two_banks():
    """A resistor wired to one summing node cannot belong to another."""
    banks = (_bank("alpha", (1e3, 1e4)), _bank("beta", (1e4,)))

    with pytest.raises(ValueError, match="belongs to both"):
        CalibrationDefaults(banks=banks, **_NOMINALS)


def test_calibration_rejects_a_resistor_claimed_twice_in_one_bank():
    """Repeating a resistor inside a bank says nothing new about the hardware."""
    with pytest.raises(ValueError, match="twice"):
        CalibrationDefaults(banks=(_bank("alpha", (1e3, 1e3)),), **_NOMINALS)


def test_calibration_rejects_a_duplicate_bank_name():
    """Two banks cannot share one label, since the name identifies the group."""
    banks = (_bank("alpha", (1e3,)), _bank("alpha", (1e4,)))

    with pytest.raises(ValueError, match="duplicate bank name"):
        CalibrationDefaults(banks=banks, **_NOMINALS)


@pytest.mark.parametrize("name", ["", "   "], ids=["empty", "blank"])
def test_calibration_rejects_an_empty_bank_name(name):
    """A bank name is a label, so whitespace alone is not one."""
    with pytest.raises(ValueError, match="bank name"):
        CalibrationDefaults(banks=(_bank(name, (1e3,)),), **_NOMINALS)


def test_calibration_rejects_a_bank_without_resistors():
    """A bank with no resistor shares its constants with no channel."""
    with pytest.raises(ValueError, match="at least one resistor"):
        CalibrationDefaults(banks=(_bank("alpha", ()),), **_NOMINALS)


@pytest.mark.parametrize("ohm", [0.0, -1.0, math.inf, math.nan])
def test_calibration_rejects_a_non_positive_resistor(ohm):
    """A transimpedance must be a finite, positive resistance."""
    with pytest.raises(ValueError, match="finite and positive"):
        CalibrationDefaults(banks=(_bank("alpha", (ohm,)),), **_NOMINALS)


@pytest.mark.parametrize("field_name", ["du_v", "i_amp_a"])
def test_calibration_rejects_a_non_finite_channel_constant(field_name):
    """An offset or bias current is a real number, never an infinity."""
    bank = _bank(**{field_name: math.nan})

    with pytest.raises(ValueError, match=field_name):
        CalibrationDefaults(banks=(bank,), **_NOMINALS)


def test_calibration_accepts_zero_and_negative_channel_constants():
    """An offset and a bias current may sit at zero or either polarity."""
    bank = _bank(du_v=0.0, i_amp_a=-1e-9)

    assert CalibrationDefaults(banks=(bank,), **_NOMINALS).banks == (bank,)


@pytest.mark.parametrize("field_name", sorted(_NOMINALS))
def test_calibration_rejects_a_non_finite_scalar(field_name):
    """The node transfer constants are measurements, so they are finite."""
    with pytest.raises(ValueError, match=field_name):
        _calibration(**{field_name: math.nan})


def test_calibration_accepts_a_positive_v_diff_linear_window():
    """A measured differential window is declared and read back unchanged."""
    assert _calibration(v_diff_linear_v=1.25).v_diff_linear_v == 1.25


def test_calibration_v_diff_linear_window_defaults_to_none():
    """A driver that does not measure the window leaves it undeclared."""
    assert _calibration().v_diff_linear_v is None


@pytest.mark.parametrize("value", [0.0, -1.0, math.inf, math.nan])
def test_calibration_rejects_a_non_positive_v_diff_linear_window(value):
    """The window is a positive width, so zero, negative or non-finite is invalid."""
    with pytest.raises(ValueError, match="v_diff_linear_v"):
        _calibration(v_diff_linear_v=value)
