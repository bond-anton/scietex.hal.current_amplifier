# EBIC v1.0 preamp: analog architecture

Reference for the analog signal chain of the `EBIC_Preamp` v1.0 board and the
consequences it has for the semantic amplifier layer
(`EBICModbusV1Amplifier`) that sits on top of the relay driver in
`scietex.ebic.modbus.v1`.

## 1. Scope

**In scope.** The two-stage signal chain, the relay-controlled elements that
configure it, the bias and compensation injection points, the signal equations,
the clipping limits and the resulting full-scale input current, the relay budget,
what the digital interface can and cannot reach, and the mapping of the analog
architecture onto the HAL capability contract in
`scietex.hal.current_amplifier.base.capabilities`.

**Out of scope.** The Modbus register map and transport behaviour — see
[../README.md](../README.md) and the driver package under
`src/scietex/hal/current_amplifier/scietex/ebic/modbus/v1/`. The per-relay
function, coil index and GPIO pin of all 17 relays are documented in
[relay-function-map.md](relay-function-map.md); this document uses the relay
numbers from that map and discusses the analog architecture behind them.

## 2. Block diagram

Signal path, single BNC input, two stages. Elements marked `[relay]` are
relay-controlled. `clip` marks where a stage saturates.

```
                    Vbias (external, level not readable)
                     |                          |
             [BIAS ENABLE, 1 relay]            |
                     |                          |
                     v                          v
 BNC --[CH SEL]--> +-------------+  Vpre   +----------------+  Vout
       2 relays    | STAGE 1     |-------->| STAGE 2        |-------> OUT
 Iin ------------> | pre-amp TIA | /-5 V   | booster        | /-10 V
                   | (+) <--Vbias|  clip   | G = 1/3/10/30  |  clip
                   +------+------+         | (ref)<--Vbias  |
                          | Rf bank        |        + Vcomp |
                   +------+-------+        +----------------+
                   | Low-Z 1k-1M   | 4 rly        ^
                   | High-Z 10M-10G| 4 rly        |
                   +---------------+         Vcomp (external)
                                          [COMP ENABLE, 1 relay]
```

The diagram draws the selected path only. The unselected channel is kept in a
defined state by relay 2, which closes its feedback, and relay 3 selects which of
the two stage-1 outputs reaches the booster.

Relay-controlled elements in the diagram, counted:

| Element | Relays |
| --- | --- |
| Channel select (relays 1–2) | 2 |
| Booster source (`OUT1`/`OUT2`, relay 3) | 1 |
| `Rf`, high-Z bank (relays 5–8) | 4 |
| `Rf`, low-Z bank (relays 9–12) | 4 |
| Gain select (one relay per non-unity gain) | 3 |
| Bias enable | 1 |
| Compensation enable | 1 |
| Bias/compensation source select | 1 |
| **Total** | **17** |

All 17 relay outputs are accounted for by this description; see §8 for the relay
budget and [relay-function-map.md](relay-function-map.md) for the per-relay
functions. Every relay is a TE/AXICOM **IM03** (2 form C, monostable, 5 VDC coil);
the switching timing and the settle delay built on it are in §4.

## 3. Stage 1 - pre-amplifier

A transimpedance stage, current to voltage, driven from a single BNC input.

- Relay 1 selects the active input path: the low-Z channel or the high-Z channel.
  Relay 2 closes the feedback of the deselected channel, so the unused stage stays
  in a defined state; the two relays always carry the same coil value.
- Each channel owns **four** feedback resistors `Rf`, each with its own dedicated
  relay. Eight in total, in relay order: relays 5–8 are the high-Z bank
  (10 GΩ, 1 GΩ, 100 MΩ, 10 MΩ) and relays 9–12 the low-Z bank (1 MΩ, 100 kΩ,
  10 kΩ, 1 kΩ). The relays are independent; there is no binary encoding among
  them.
- The stage is rated for a maximum output of **+/-5 V**. At that level the
  **Overcurrent** signal goes active (high = active). The signal is generated on
  the board but never reaches a register; see §9.
- Bias voltage, when enabled, is applied to the non-inverting (`+`) input of the
  pre-amplifier.

Combined feedback resistors are explicitly out of scope for this driver. The
contract exposes exactly the eight discrete `Rf` values. At rest — after any
completed write and the driver's own verification read — the active channel has
exactly one engaged `Rf`; a readback naming zero or several resistors of the
active channel decodes to `feedback_resistor_ohm = None`. The four same-bank `Rf`
resistors share both terminals, so two closed same-bank relays form a genuine
parallel resistance `R1*R2/(R1+R2)`. The driver deliberately passes through that
state during a same-bank change (make-before-break, §4); it is electrically
defined but not a supported *selection* (§11).

## 4. Stage 2 - booster

An instrumentation amplifier providing dimensionless voltage gain after the
pre-amp.

- Discrete gains **1, 3, 10, 30**, selected by three relays (14–16); ×1 is the
  absence of all three.
- The bias and compensation voltages are **summed** on the booster's second
  (reference) input and **subtracted** from the pre-amplifier signal.
- Powered from **+/-12 V**; the output is linear over **+/-10 V**.

The two selectors use the same ordering policy, because both are parallel
networks. The four same-bank `Rf` resistors share both terminals, and the
booster's gain relays switch parallel `Rg` elements of an instrumentation
amplifier, so closing a gain relay alongside another is an electrically defined
state — a second `Rg` in parallel — exactly as two closed same-bank `Rf` relays
form `R1*R2/(R1+R2)`. Both selectors are therefore **make-before-break**: the
driver engages the target relay first, then releases the others.

A same-bank `Rf` change engages the target relay first, then writes the channel
relays and relay 3, then releases the old `Rf`. The intermediate value is a small
step — 1 kΩ || 10 kΩ = 909 Ω, about 10 % — and remains linear. Cross-bank `Rf`
changes already kept a feedback path engaged and still do.

**Gain-change transient.** The booster is an instrumentation amplifier whose
gain follows `G = 1 + k/Rg` for a single gain-setting resistor `Rg`. Closing two
`Rg` relays puts the resistors in parallel, so

```
1/Rg_p = 1/Rg1 + 1/Rg2
G_p    = 1 + k/Rg_p = 1 + k/Rg1 + k/Rg2 = 1 + (G1 - 1) + (G2 - 1) = G1 + G2 - 1
```

The transient pair is therefore a **higher** gain than either endpoint, never an
intermediate one, and it is always upward regardless of which direction the gain
is changed:

- ×3 ↔ ×10 passes through ×12 (20 % over ×10);
- ×3 ↔ ×30 passes through ×32 (6.7 % over ×30);
- ×10 ↔ ×30 passes through ×39 (30 % over ×30);
- ×1 ↔ any gain forms no pair: ×1 is `Rg` open, so nothing is engaged and
  nothing releases — no overshoot.

`Rg` open is exactly unity gain, so the booster cannot be driven into open-loop
saturation in either state; the in-amp's internal feedback loops stay closed
through the gain-setting network. The reason to prefer make-before-break on gain
is transient magnitude, not loop integrity: the overshoot stays within 1.3× of
the higher endpoint, whereas releasing first collapses the gain to unity — a 30×
dip for a ×30 selection.

A gain change engages the target gain relay first, then releases the others.
`×1` is the all-relays-open state and the power-on default working gain, so it
has no engage step: it only releases whichever gain relay was engaged.

**Command order is made physical by a settle delay.** If the new relay closes
before the old one releases, the output overshoots to `G1 + G2 - 1`. If the old
relay releases first, the gain momentarily becomes unity instead — a dip rather
than an overshoot. The driver now selects the first case by construction. It
places a barrier immediately after the last engage write of a plan and awaits it
before any write that depends on it: for a gain change that is the release of
the other gain relays; for a cross-bank `Rf` change it is the channel-select
write and the release of the old `Rf`. The barrier is `relay_settle_s`
(`DEFAULT_RELAY_SETTLE_S = 0.008`, 8 ms), a keyword-only argument of
`EBICModbusV1Amplifier`; `0` disables it and a negative value raises
`ValueError`. It is `asyncio.sleep`, never a blocking sleep. The delay is
per-transition: a plan with no engage step — gain to ×1, or a repair where the
target relay is already engaged — has no barrier and no delay, and a plan that
produces no writes produces no delay.

### Relay settle time — TE/AXICOM IM03

The relays are TE/AXICOM **IM03**, 2 form C (DPDT), monostable, 5 VDC coil. The
switching figures come from TE datasheet **108-98001 Rev. M, 04-2011, page 1,
"Contact Data"**:

| Parameter | Typical | Maximum |
| --- | --- | --- |
| Operate time | 1 ms | 3 ms |
| Contact bounce | 1 ms | 5 ms |
| Release time, no coil suppression diode | 1 ms | 3 ms |
| Release time, with a suppression diode across the coil | 3 ms | 5 ms |

The datasheet does not specify a maximum switching/repetition rate.

A relay is reliably closed only after both the operate time and the contact
bounce have elapsed, so the floor is `3 ms + 5 ms = 8 ms`. The suppression-diode
figure delays only the *release*, which lengthens make-before-break rather than
shortening it, so it does not raise the floor. The 8 ms is a conservative
worst-case sum: TE publishes the two maxima separately and does not state that
they occur on the same operation.

**Cost against the bus.** A `FC05` request is 8 bytes and the device echoes 8
bytes, so one await round-trip is `16 bytes * 10 bits / baud` at 8N1. At the
19200 default that is about 8.3 ms, already covering the floor on its own; the
barrier adds its delay unconditionally on top, making the guarantee independent
of baud. At 57600 (about 2.8 ms) or 115200 (about 1.4 ms) the bus alone would
not cover it — that is the case the delay exists for. The guarantee the driver
makes is only that the delay is at least the computed floor; the driver does not
measure relay behaviour.

## 5. Bias and compensation

Both are applied from external analog voltages. Relay 13 selects, for bias and
compensation together, between an external DAC and a manual source. The DAC is an
external device the MCU never drives: the firmware instantiates only `USART1`,
enables no ADC/DAC/I2C/SPI peripheral, and rejects Modbus writes to every holding
register beyond the two communication settings. The board boots with relay 13
selecting the manual source (`DEFAULT_RELAY_LEVEL 1U`, `globals.h:78`). There is
**no level control** over Modbus for either signal: the board can enable or
disable each (relays 4 and 17) and select the source (relay 13), nothing more, so
`dc_bias.level` and `compensation.level` remain permanently unsupported for this
board and firmware (§9, §11).

| Signal | Enable relay | Reaches pre-amp `+` | Reaches booster ref | Effect |
| --- | --- | --- | --- | --- |
| Bias (`Vbias`) | 1 | yes | yes | Sets the pre-amp DC operating point and cancels at the output |
| Compensation (`Vcomp`) | 1 | no | yes | Nulls DC input current at the output |

The asymmetry is deliberate. Bias enters the pre-amp `+` input, so it shifts the
pre-amp operating point; because the same `Vbias` is also summed into the booster
reference, it cancels at the amplifier output. Compensation reaches only the
booster reference, so it removes a DC error at the output without moving the
pre-amp.

Compensation is required at high gain because a small DC input current produces
an output offset that is multiplied by `G`. At `G = 30` an uncorrected offset
that is harmless at unity gain pushes the output past the +/-10 V linear range;
`Vcomp` nulls it.

## 6. Signal equations

Stage 1 is an inverting transimpedance stage; stage 2 is an inverting booster
whose reference input sums bias and compensation. The model starts at the
instrumentation amplifier and stops at the volts the output source reports as this
amplifier's output:

```
Vp          = du - Rf * (I_in + i_amp)
node_v_comp = (comp_dac_v - v_null_comp) * node_gain_comp
node_v_bias = (bias_dac_v - v_null_bias) * node_gain_bias
V_out       = v0 + polarity * gain * (node_v_comp - Vp)
```

`V_bias` не входит в передачу: `Vp` уже определён как `V_preamp_out − V_bias`, а
ин-амп видит `(V_bias + node_v_comp) − V_preamp_out`, поэтому смещение
сокращается.

`Vp` is the pre-amp summing node. `du` and `i_amp` are the summing-node offset and
the amplifier's own input current of the **selected bank** — the `du_v` and
`i_amp_a` of the `CalibrationDefaults` bank that owns the selected `Rf`. A bank is
a named group of feedback resistors served by one op-amp channel, so the equation
reads the same for a board with one channel and for a board with many.

`node_v_comp` and `node_v_bias` are node voltages — the compensation and bias DACs'
realized volts mapped onto the summing node through the board wiring — not the DAC
volts themselves. `gain` is the instrumentation amplifier's gain alone. How the
output source turns that gain into the volts it reports is not this package's
concern: `v0` and `polarity` describe the reported output rather than the analog
chain, and this board's read path is non-inverting, so `polarity = +1`.

The voltage the bias DAC puts across the sample never enters the current
equation: the bias terms cancel in the in-amp differential by design, and
`node_v_bias` is only the residue of an imperfect cancellation.

**Sign convention (confirmed).** `Vp` falls as the measured current rises: at
`Rf = 1 MOhm, G = 1` a `+100 nA` source reads `3.1854 V` against a `2.87 V`
zero-current reading. `V_out` therefore rises with the current. This is fixed by
the board design, not assumed, and is recorded in §11.

## 7. Limits and full-scale current

Two clipping conditions bound the input current. `Vpre` here is the stage-1
output and `Vout` the booster output; neither is the `V_out` of §6, which is what
the output source reports through its own offset and polarity.

- **Pre-amp clip:** `|Vpre| <= 5 V`, so `|Iin| <= 5 / Rf_ch` (bias ignored, as
  it cancels and is set only to establish the operating point).
- **Booster clip:** `|Vout| <= 10 V`, and `Vout ~= G * Rf_ch * Iin`, so
  `|Iin| <= (10 / G) / Rf_ch` (compensation assumed nulled).

Together:

```
I_fullscale(G) = min(5, 10/G) / Rf_ch
```

| Gain `G` | `10/G` [V] | `min(5, 10/G)` [V] | Binding limit |
| --- | --- | --- | --- |
| 1 | 10.0 | 5.0 | Pre-amp (and therefore Overcurrent) |
| 3 | 3.33 | 3.33 | Booster |
| 10 | 1.0 | 1.0 | Booster |
| 30 | 0.33 | 0.33 | Booster |

The pre-amp is the binding limit only at `G = 1`; at `G = 3, 10, 30` the booster
output clips first.

The binding table describes settled gains. During a gain change the transient
pair reaches `G1 + G2 - 1`, so a ×10 ↔ ×30 change momentarily reaches ×39; an
output already within 30 % of the ±10 V rail clips during that overlap even
though the settled gain would not.

Full-scale input current per resistor, computed by `I = min(5, 10/G) / Rf`
with the `Rf` values from the relay map.

| Channel | Relay | `Rf` [Ω] | `I_fullscale(1)` [A] | `I_fullscale(3)` [A] | `I_fullscale(10)` [A] | `I_fullscale(30)` [A] |
| --- | --- | --- | --- | --- | --- | --- |
| low-Z | 9 | 1 MΩ (1 000 000) | 5.00e-6 | 3.33e-6 | 1.00e-6 | 3.33e-7 |
| low-Z | 10 | 100 kΩ (100 000) | 5.00e-5 | 3.33e-5 | 1.00e-5 | 3.33e-6 |
| low-Z | 11 | 10 kΩ (10 000) | 5.00e-4 | 3.33e-4 | 1.00e-4 | 3.33e-5 |
| low-Z | 12 | 1 kΩ (1 000) | 5.00e-3 | 3.33e-3 | 1.00e-3 | 3.33e-4 |
| high-Z | 5 | 10 GΩ (10 000 000 000) | 5.00e-10 | 3.33e-10 | 1.00e-10 | 3.33e-11 |
| high-Z | 6 | 1 GΩ (1 000 000 000) | 5.00e-9 | 3.33e-9 | 1.00e-9 | 3.33e-10 |
| high-Z | 7 | 100 MΩ (100 000 000) | 5.00e-8 | 3.33e-8 | 1.00e-8 | 3.33e-9 |
| high-Z | 8 | 10 MΩ (10 000 000) | 5.00e-7 | 3.33e-7 | 1.00e-7 | 3.33e-8 |

## 8. Relay budget

| Function | Relays |
| --- | --- |
| Channel selection (relays 1–2) | 2 |
| Booster source (relay 3) | 1 |
| Bias enable (relay 4) | 1 |
| `Rf`, low-Z and high-Z (relays 5–12) | 8 |
| Gain select (relays 14–16) | 3 |
| Compensation enable (relay 17) | 1 |
| Bias/compensation source select (relay 13) | 1 |
| **Total** | **17** |

All 17 relay outputs are accounted for. The per-relay function table, with coil
index and GPIO pin, is in [relay-function-map.md](relay-function-map.md).

## 9. What Modbus can and cannot reach

The firmware exposes coils, holding registers and read-only identity, and has no
input pins and no ADC: every GPIO is an output. A board signal that is not routed
to a coil or register cannot be observed over the bus.

| Quantity | Present on board | Reachable over Modbus |
| --- | --- | --- |
| Overcurrent (pre-amp `+/-5 V`) | signal may exist (comparator) | yes since firmware `f895ca8` - input register 53 (FC04), live; older firmware answers exception 2 and the driver reports `None` |
| Output overload / clipping | yes (analog behaviour) | no - no measurement path |
| Bias level | external voltage | no - no readback, no level control |
| Compensation level | external voltage | no - no readback, no level control |
| Bias/compensation source (DAC vs manual) | yes (relay 13) | yes - coil writable; the DAC level is not |
| Enable states (bias, compensation, relays) | yes | yes - coils 0-16, readable by FC01, writable by FC05/FC0F |
| Bandwidth / filtering | fixed by design | no - not adjustable, not reportable |
| Invert | wired at `+1` (no relay) | no - not switchable, not readable |
| Voltage / current measurements | absent | absent |

The Overcurrent comparator has a status path only in firmware `f895ca8` and
later: input register 53 is a live, unlatched word that reads 1 while the
comparator is active and 0 when it is clear. Earlier firmware has 53 input
registers (0-52) and answers register 53 with Modbus exception 2 (illegal data
address). The firmware version alone does not distinguish the builds, so the
driver probes the register lazily on the first read: exception 2 marks it absent
and later reads stay local and return `None`. A transport-level failure followed
by a successful request clears that latch, because a device that was unreachable
and is reachable again may have been reflashed; only the next read re-probes.
Every other failure returns `None` without changing the latch, so a bus error
cannot permanently disable the feature. The capability is
advertised as `IndicationCapabilities(present=True, read=True)` regardless, and
`AmplifierState.input_overcurrent` is `None` when the register is unavailable.
Whether the signal reaches a connector remains hardware-documentation only and
does not change the driver contract (§11). `output_overload` has no detector and
stays `IndicationCapabilities()`.

Bias and compensation come from a manual source or from an external DAC, selected
together by relay 13. The MCU never drives the DAC — only `USART1` is
instantiated, and Modbus writes beyond the two communication settings are
rejected — so the DAC level is not settable or readable over Modbus, and the
`*.level` members stay permanently unsupported (§11).

## 10. Mapping to the HAL capability contract

Field and property names are those of
`src/scietex/hal/current_amplifier/base/capabilities.py`. `Access(read, write)`
is used for switches, `SelectableCapabilities[float]` for switches with a domain.
`BandwidthCapabilities` describes the bandwidth, which may be fixed rather than
selectable, and `IndicationCapabilities(present, read)` describes status flags,
since a signal can exist without being readable.

| Contract member | Mapping for this board | Notes |
| --- | --- | --- |
| `output_voltage.min_v` / `max_v` | `-10.0` / `+10.0` | Static geometry of the booster's linear range |
| `boost.gain` | `SelectableCapabilities(access=Access(read=True, write=True), options=(1.0, 3.0, 10.0, 30.0))` | Readable and writable through the gain relays; ×1 is all gain relays off. A gain change is make-before-break, and ×1 has no engage step (it releases only). Implemented by `EBICModbusV1Amplifier` |
| `boost.default_gain` | `1.0` | Unit gain at power-on |
| `preamp.feedback_resistor` | `SelectableCapabilities` over `(1_000.0, 10_000.0, 100_000.0, 1_000_000.0, 10_000_000.0, 100_000_000.0, 1_000_000_000.0, 10_000_000_000.0)` | The single selectable pre-amp control. The resistor list is `1 kΩ … 1 MΩ` and `10 MΩ … 10 GΩ`; which of them share an op-amp channel is the driver's business and is declared as `CalibrationDefaults.banks`, not as a capability value. Implemented by `EBICModbusV1Amplifier`; a same-bank change is make-before-break and a cross-bank change keeps a feedback path engaged |
| `preamp.max_output_v` | `5.0` | Static geometry: pre-amp clip point, where Overcurrent trips |
| `preamp.range` | no longer a contract member | Derived: `min(preamp.max_output_v, amplifier_swing / G) / Rf` |
| `input_overcurrent` | `IndicationCapabilities(present=True, read=True)` | Read from input register 53; `None` on firmware that answers exception 2 (§9) |
| `output_overload` | `IndicationCapabilities()` | No detector: clipping is a rail behaviour, not a flag (§9) |
| `bandwidth` | `BandwidthCapabilities()` (falsy) | Fixed by the analog design, value unknown, not selectable, not reportable |
| `dc_bias.enabled` | `Access(read=True, write=True)` | Bias enable relay 4; readable and writable |
| `dc_bias.level` | `Access()` (both `False`) | Absent: external voltage, no readback, no level control |
| `input_compensation.enabled` | `Access(read=True, write=True)` | Compensation enable relay 17 |
| `input_compensation.level` | `Access()` (both `False`) | Absent: external voltage, no readback, no level control |
| `bias_compensation_source` | `SelectableCapabilities(access=Access(read=True, write=True), options=(BiasCompensationSource.MANUAL, BiasCompensationSource.DAC))` | The shared source relay 13 drives for bias and compensation; `MANUAL` is the power-on state |
| `filters` | `FilterCapabilities()` | Absent: no filter relays, fixed filtering |
| `invert_output` | `InversionCapabilities(fixed=1)` | Polarity wired at `+1` by the signal path: neither readable nor writable, and the `fixed` declaration is what keeps the group truthy |
| `calibration` | `CalibrationDefaults(banks=_PREAMP_BANKS, node_gain_comp=2.0, node_gain_bias=2.0, v_null_comp=2.5, v_null_bias=2.5, v_diff_linear_v=1.0)` | Driver-declared factory constants: the bank grouping (`PreampBank`: name, `rf_ohms`, `du_v`, `i_amp_a`) and the five scalars; an empty `banks` tuple is the unmeasured state, `None` when a driver declares none |
| `calibration.v_diff_linear_v` | `1.0` | Nominal half-width of the in-amp's linear differential window, where the back-to-back diode pairs across its inputs begin to conduct. It bounds the usable input-current span more tightly than the output rails at low gain; the value is a per-board measurement, re-measured from the clamp rather than assumed from the diodes' forward voltage |

### Derived input-current range

The input-current range is not a control: it follows from the selected feedback
resistor, the boost gain and the two clip points. With this board's 5 V pre-amp
ceiling and 10 V booster swing,

```
I_range = min(preamp.max_output_v, amp_swing_v / boost_gain) / Rf
```

which is the `min(5, 10/G) / Rf` rule of §7: the pre-amp binds at `G = 1` and the
booster at `G = 3, 10, 30` (see the binding table in §7).

The capability API exposes the same rule on `PreampCapabilities`, where the
caller supplies the swing: `input_current_range_a(rf, gain, swing)`,
`preamp_limited_current_a(rf)` and `output_ceiling_v(gain, swing)`. The first and
the third return `None` when the pre-amp ceiling or the amplifier swing is
unknown; `preamp_limited_current_a` ignores the booster altogether.

This is the booster clip, not the ceiling of a readable signal. The digitizer's
span and the per-range null set what can actually be digitised, and the HAL
models neither, so the readable ceiling is a product-layer property (see
«Что из этого следует для потолка читаемого сигнала»).

The channel designator is not a *preamp-control* member: `feedback_resistor` is a
flat `SelectableCapabilities`, and choosing an `Rf` already determines the
channel, so the selector needs no second value. The grouping is not absent from
the contract, though — it lives in `calibration.banks`. Each `PreampBank` names a
group of feedback resistors served by one op-amp channel and carries that
channel's `du_v` and `i_amp_a`; the number of banks is arbitrary and the name is
an opaque label, so `base/` neither names a channel nor enforces a count. This
board declares two banks, built at import time from the relay map's
resistor-to-channel assignment (`_PREAMP_BANKS` over `_CHANNEL_BY_OHM`), so
`RF_RELAY` / `RF_CHANNEL` stay the single source of that split.

`AmplifierState.preamp_range` is gone for the same reason: the range is derived
from `feedback_resistor_ohm`, `boost_gain` and the clip limits, and it is not
readable on this board anyway.

### State snapshot and derived quantities

The raw `EBICModbusV1Preamp` returns an `AmplifierState` whose measured fields
are all `None` and whose filter tuple is empty, plus `input_overcurrent` from
input register 53 when the firmware implements it. By the contract's own
definition (`base/data.py`), `None` means "this driver cannot report the field"
— not zero, not off — so on firmware without register 53 the flag is `None`.

The semantic `EBICModbusV1Amplifier` decodes the coil readback into that same
snapshot: it fills `feedback_resistor_ohm`, `boost_gain`, `dc_bias_enabled` and
`input_compensation_enabled`, and leaves every measured quantity `None` and the
filter tuple empty. A coil pattern that does not name exactly one resistor of the
active channel, or whose gain relays are not one-hot, yields `None` for that
field; the strict getter raises `UnexpectedResponse` rather than guessing. A
readback taken during a same-bank `Rf` transition is likewise ambiguous — two
resistors are engaged — and decodes to `None`; the driver's own verification read
happens after the transition completes.

### Chosen driver defaults (D1, D3)

- **D1 — booster source.** The firmware states OUT1 is the high-Z output and OUT2
  the low-Z output (commit `b83e474`). The driver always routes the selected
  channel's output to the booster: `relaymap.BOOSTER_COILS` maps low-Z to
  relay-3 coil 1 (OUT2) and high-Z to coil 0 (OUT1), and `select_feedback_resistor`
  writes it on every channel change. Relay 3 is independent in hardware; the
  non-contract `set_booster_source(out2)` overrides the tracking.
- **D3 — both selectors make-before-break.** `Rf` and gain are parallel networks,
  so both changes engage the target relay before releasing the others. A same-bank
  `Rf` change forms a defined parallel resistance (`R1*R2/(R1+R2)`) and cross-bank
  changes keep a feedback path engaged; the gain relays switch parallel `Rg`
  elements, so a gain change forms a higher parallel gain `G1 + G2 - 1` (upward,
  not intermediate), and ×1 has no engage step because it is the all-relays-open
  state — it releases the engaged relay only. The ordering is made physical by a
  settle barrier: after the last engage write the driver awaits `relay_settle_s`
  (`DEFAULT_RELAY_SETTLE_S = 0.008`, 8 ms, the IM03 operate + bounce maximum)
  before any dependent write, so the overshoot case is selected by construction
  rather than by relay timing; `0` disables it (§4).

The derived helpers are computable from the capability set alone:
`total_transconductance(feedback_resistor_ohm, boost_gain)` returns
`feedback_resistor_ohm * boost_gain` in V/A and rejects a non-positive resistor;
`max_output_swing_v()` returns `min(|min_v|, |max_v|)` in V;
`preamp_limited_current_a(feedback_resistor_ohm)` returns
`max_output_v / feedback_resistor_ohm` and ignores the booster;
`output_ceiling_v(boost_gain, amplifier_swing_v)` returns
`min(max_output_v, amplifier_swing_v / boost_gain)` in V; and
`input_current_range_a(feedback_resistor_ohm, boost_gain, amplifier_swing_v)`
returns that ceiling divided by `feedback_resistor_ohm` in A.
`preamp_limited_current_a` returns `None` when the pre-amp ceiling is unknown;
`output_ceiling_v` and `input_current_range_a` return `None` when the pre-amp
ceiling or the swing is unknown. They take the resistor, gain and swing as
arguments, so they do not depend on a populated snapshot.

## 11. Resolved questions

### Resolved (firmware / policy)

- [x] OUT1/OUT2 ↔ channel correspondence: firmware commit `b83e474` states OUT1
      is the high-Z output and OUT2 the low-Z output (§8).
- [x] Booster source tracking: relay 3 is independent in hardware, but the driver
      always routes the selected channel's output to the booster via
      `relaymap.BOOSTER_COILS`; `set_booster_source(out2)` overrides it (§8).
- [x] Gain and `Rf` make-before-break: both selectors drive parallel networks
      (the gain relays add parallel elements; same-bank `Rf` resistors share both
      terminals), so the driver engages the target relay before releasing the
      others and the loop is never commanded open. A gain change engages the target
      gain relay first and releases the rest; ×1 has no engage step and only
      releases the engaged relay, since it is the all-relays-open state. A settle
      barrier of 8 ms (IM03 operate + bounce maxima) is awaited after the engage
      write, so the overlap is deterministic; it is configurable via
      `relay_settle_s` (§4).

### Resolved (firmware evidence)

- [x] DAC path (relay 13): the DAC is an external device the MCU never drives.
      The firmware enables no ADC/DAC/I2C/SPI peripheral and instantiates only
      `USART1`; Modbus rejects writes beyond the two communication settings; the
      EEPROM map holds only slave address, baud index and serial number. Relay 13
      therefore selects between an external DAC and a manual source and boots on
      the manual source (`DEFAULT_RELAY_LEVEL 1U`). `dc_bias.level` and
      `compensation.level` are permanently unsupported, not "not yet
      implemented"; the driver never writes relay 13 implicitly (§5, §9).
- [x] Overcurrent: readable since firmware `f895ca8` through input register 53
      (FC04), one live unlatched word, 1 = active. Older firmware answers
      exception 2, which the lazy probe latches as "register absent" so
      `AmplifierState.input_overcurrent` is `None` rather than a false clear; a
      reconnect after a transport-level outage clears the latch and re-probes
      once (§9). `output_overload` has no detector and stays absent.

### Resolved (board design)

- [x] Sign convention: the pre-amp is inverting and the booster is inverting with
      bias and compensation summed on its reference, so the two inversions cancel
      and the overall stage is non-inverting with respect to `Iin`; the summing
      node `Vp` falls as the current rises while the output `V_out` rises.
      `Vbias` cancels. The polarity is fixed at `+1` by the signal path, not
      absent: `InversionCapabilities(fixed=1)` declares the wiring, and the group
      stays truthy without being readable or writable. The derivation is in §6.

### Settled by policy

- [x] Parallel `Rf`: combined feedback resistors are not a supported *selection*.
      The contract exposes the eight discrete values and, at rest, the active
      channel has exactly one engaged `Rf`; a doubly-engaged bank decodes to
      `None`. A same-bank change nonetheless passes through a parallel pair,
      because the resistors share both terminals and make-before-break keeps the
      loop closed (§4). That transient state is electrically defined
      (`R1*R2/(R1+R2)`) but is never a target selection (§3).
- [x] Gain-change transient: resolved by make-before-break. The gain relays switch
      parallel `Rg` elements, so a transient pair is a higher gain, not an
      intermediate one — `G1 + G2 - 1`, upward for every direction: ×3 ↔ ×10 →
      ×12, ×3 ↔ ×30 → ×32, ×10 ↔ ×30 → ×39. ×1 is `Rg` open and forms no pair.
      The overshoot, not a unity dip, is selected by construction: the driver
      awaits the 8 ms IM03 settle barrier after the engage write and before the
      release, so the new relay is closed before the old one opens (§4). `Rg`
      open is unity gain, so the booster cannot saturate either way.

## Измеренная характеристика тракта (2026-12-01, предварительно)

> **ПРЕДВАРИТЕЛЬНО.** Живые стендовые данные тракта
> преамп → инструментальный усилитель → усилитель напряжения на плате
> `ebic-0001`. Оператор перепроверит их на следующий день; до подтверждения все
> числа ниже считать предварительными.

### Откуда берётся `output_voltage_v`

`output_voltage_v` читается из сервиса усилителя напряжения. Он оцифровывается
в диапазоне `0…~5.5 В`: вывод МК даёт максимум `3.3 В`, делитель с
`divider_ratio = 0.6` растягивает шкалу до `5.5 В` полного диапазона
(`3.3 / 0.6 = 5.5`). Выше `5.5 В` значение **насыщается** (упор АЦП), то есть
любое реальное напряжение больше `5.5 В` читается как `5.5000 В`.

### Свип `Rf` при усилении преампа `G = 1` (вход оставлен подключённым)

| `Rf` | `output_voltage_v` (M), В |
| --- | --- |
| 1 кОм | 2.9067 |
| 10 кОм | 2.8317 |
| 100 кОм | 2.8800 |
| 1 МОм | 3.1567 |
| 10 МОм | 5.4383 (насыщение) |
| 100 МОм | 5.5000 (насыщение) |

### Свип усиления при `Rf = 1 МОм`

| `G` | `output_voltage_v` (M), В |
| --- | --- |
| 1 | 3.1683 |
| 3 | 3.7250 |
| 10 | 5.4767 (насыщение) |
| 30 | 5.5000 (насыщение) |

### Точка нулевого сигнала: открытое наблюдение `M ≈ 2.87 В`

Записи `Rf`-свипа указывают на нуль около `M ≈ 2.87 В` (разброс `±0.04`). Это
**открытое наблюдение**, которое будет учтено на отдельном этапе калибровки,
а не изменение рабочей модели сейчас:

1. Близкие к нулю точки (`1 кОм`, `10 кОм`) читают `~2.83…2.91 В` — это уровень
   при (почти) нулевом токе.
2. Пара `1 МОм → 10 МОм` даёт отношение сигналов
   `(5.4383 − 2.87) / (3.1567 − 2.87) ≈ 8.95 ≈ 10` при нуле `2.87 В`; при нуле
   `2.5 В` то же отношение даёт `≈ 6.6`. Поскольку `Rf` вырос в 10 раз, отношение
   около 10 согласуется с данными лучше, поэтому по замерам нуль смещён к
   `≈2.87 В`.

### Линейность тракта усиления

Шаг `G = 1 → 3` дал отношение сигналов `2.8…3.0`, то есть путь усиления
инструментального усилителя линеен и реле усиления действительно срабатывают
(переключение честно меняет коэффициент).

### Исходная модель приложения (заменена 2026-12-01)

Исходная версия приложения использует нуль `2.5 В` и масштаб `×2`:

```
V_final = (output_voltage_v − 2.5) × 2
Vcomp   = (V_adc_comp − 2.5) × 2
Iin     = ( V_final / (finalGain · G) − Vcomp ) / Rf
```

где:

- `finalGain = 5` — усиление усилителя напряжения (со слов оператора, требует
  проверки);
- `G` — `boost_gain` преампа;
- `Rf` — сопротивление обратной связи преампа.

### Калибровка нуля и масштаба — отдельный последующий этап

Модель `2.5 В`/`×2` заменена точечной подгонкой по эталону (см. следующий
раздел); повторяемая процедура калибровки — по-прежнему отдельный этап.
Уравнения §6 и §7 описывают аналоговую геометрию (`Vp`, `V_out`,
`I_fullscale`) и этой подгонкой не затрагиваются: речь идёт только о трактовке
`output_voltage_v` как отсчёта.

### Уточнённая модель по эталонному входу (2026-12-01, вечер)

> **Историческая справка.** Ниже — стендовая подгонка 2026-12-01 в прежней форме
> `current_model.py` (`V0`, `Kv`, `dU`, `I_amp`). Действующая модель — §6: `V_out`
> считается от инструментального усилителя, а постоянные платы объявлены как
> номиналы `calibration`, которые измерение заменяет. Раздел оставлен как запись
> измерения. Потолки `Imax↑/↓` с `Kv · G · Rf` ниже — прежняя форма записи;
> действующие границы задаёт `output_window_v`, а наклон — `polarity · k_i = gain · Rf_eff`.

Эталон: `10 мВ` на `100 кОм`, то есть `100 нА`, подан на вход преампа и не
менялся между точками. Свип `Rf` × `G` (семь групп замеров) подгонялся прежней
канонической моделью:

```
Vo = V0 + Kv · G · (Vc + Vb_res − Vp)
```

где `Va = G · (Vc + Vb_res − Vp)` — выход бустера до усилителя напряжения.

- `V0 = 2.8655 В` — собственное смещение тракта, а не середина шкалы `2.5 В`;
- `Kv = 3.0534 В` на вольт на входе инструментального усилителя — сквозной
  коэффициент, включающий усилитель напряжения; это **не** `×5` (см. справку
  по `Kv` ниже);
- `dU = 0`, `I_amp = 0`, `Vb_res = 0` в стендовой подгонке: источник смещения
  был припаркован и не свипировался, поэтому модель вырождается ровно в
  прежнюю стендовую аппроксимацию;
- невязки по семи группам `≤ 19 мВ`, что при `Rf = 1 МОм` соответствует
  `≤ 6 нА`.

**Что изменилось.** Прежняя эмпирическая подгонка заменена канонической
`Vo = V0 + Kv · G · (Vc + Vb_res − Vp)`. Старая форма складывала четыре
независимые величины (`V0`, `Kv`, `dU`, `I_amp`) в два числа, которые работают
только при одном `Rf` и одном `G`, и смешивала вольты компенсации с вольтами
узла компенсации `Vc`. Каноническая форма держит каждый член отдельно: `Vc` —
напряжение на суммирующем узле после передаточной функции платы, а не отсчёт
ЦАП.

Пересчёт тех же отсчётов по этой модели:

| `Rf` | `G` | `M`, В | `I`, нА | `Imax↑`, нА |
| --- | --- | --- | --- | --- |
| 100 кОм | 1 | 2.8971 | 103.4 | 8628 |
| 100 кОм | 3 | 2.9558 | 98.6 | 2876 |
| 1 МОм | 1 | 3.1854 | 104.8 | 863 |
| 1 МОм | 1 | 3.1755 | 101.5 | 863 |
| 1 МОм | 1 | 3.1800 | 103.0 | 863 |
| 1 МОм | 3 | 3.7720 | 99.0 | 288 |

Шесть независимых конфигураций сходятся в пределах `±3 %` со средним `102 нА`;
часть этого расхождения может жить в самом эталоне (`10 мВ` на `100 кОм`).
Прежняя модель `(M − 2.5)·2 / (5·G·Rf)` на той же точке давала `272 нА` —
ошибка в `2.7` раза, почти целиком из-за неверного нуля.

Потолок сигнала берётся не из паспортных `1 В` на входе инструментального
усилителя, а из шкалы оцифровки и нуля каждого диапазона. Нуль не центрирован
между рельсами, поэтому потолков два:

```
Imax↑ = (vo_max − null(Rf, G)) / (Kv · G · Rf)
Imax↓ = (null(Rf, G) − vo_min) / (Kv · G · Rf)
```

При `Rf = 1 МОм`, `G = 1`, `vo_min = 0`, `vo_max = 5.5 В` это `0.8628 В` вверх
(`862.8 нА`) и `0.9385 В` вниз (`938.5 нА`). При `Rf = 10 МОм` и `G = 1` вход
`100 нА` уже выводит тракт в насыщение (`5.44 В`), и паспортный предел `1 В`
недостижим.

### Что из этого следует для потолка читаемого сигнала

`PreampCapabilities.input_current_range_a` считает предел как
`min(max_output_v, amplifier_swing_v / G) / Rf`, где `max_output_v` — паспортные
`±5 В` выхода преампа, а `amplifier_swing_v` — размах бустера на выходе. Это
предел **бустера**, а не читаемого сигнала: читаемый предел задают шкала
оцифровки и нуль каждого диапазона, которых HAL не располагает.
При `Rf = 1 МОм`, `G = 1` паспортная формула даёт `5 мкА` против фактических
`862.8 нА` вверх, то есть завышает диапазон в `≈5.8 раза`.

Потолок читаемого сигнала — свойство продуктового слоя: ему нужны размах АЦП и
нуль для каждого диапазона, а HAL моделирует бустер, а не оцифровку. Поэтому
предел считается в потребителе (сейчас это делает UI), а не в capability-наборе.
Менять `max_output_v` на `0.8628` было бы неверной подменой смысла поля: `5 В` —
это честный клип преампа, а `0.8628 В` — свойство другого узла. Если окажется,
что каскад всё-таки `×5`, а перед АЦП стоит делитель, изменится только
трактовка коэффициента выхода, но не `0.8628 В`.

### Входной зажим

Диоды на входе инструментального усилителя включены двумя параллельными
цепочками, по два на направление, поэтому зажим наступает при `Vf ≈ 1.3–1.5 В`,
а не при `0.7 В`. Зажим ограничивает оси компенсации и смещения, а не
измеряемый ток: выходные рельсы (около `±1.0–1.2 В` дифференциально)
достигаются раньше, и зажатый вход виден на узле компенсации, а не на выходе.

`Vf` и `v_diff_linear_v` — разные величины, и согласовывать их между собой не
следует. `Vf ≈ 1.3–1.5 В` — измеренный порог начала проводимости диодов;
`v_diff_linear_v` — полуширина, на которой передача ещё гарантированно линейна,
объявленная номинально как `1.0 В`. Линейность теряется на изломе раньше, чем
диоды открываются полностью, поэтому `v_diff_linear_v` всегда строго меньше
`Vf`. Модель и все производные диапазонов используют `v_diff_linear_v`, а не
`Vf`.

### Компенсация: напряжение на суммирующем узле

ЦАП подаёт сигнал **до** инструментального усилителя, поэтому его действие —
напряжение, а не ток: один и тот же шаг `40 мВ` даёт одинаковый сдвиг выхода при
`Rf = 100 кОм` и `Rf = 1 МОм`, а при `G = 3` сдвиг втрое больше. Связь узла —
`node_v_comp = (comp_dac_v − v_null_comp) · node_gain_comp`, и для этой платы
объявлены номиналы `v_null_comp = 2.5 В` и `node_gain_comp = 2.0`: путь ЦАП —
преобразователь `0…5 В` в `±5 В`, поэтому нуль стоит на половине шкалы, а
коэффициент узла равен двум. Измеренный наклон `6.06 В` выхода на вольт
`comp_dac_v` при `G = 3` даёт на узле `≈2.02`, то есть согласуется с номиналом.

Ранее цитировавшиеся здесь `2.454 В` и `1.985` — остатки измеренной подгонки
прежней модели, а не номинальные константы. Номинал описывает схему платы,
измеренная калибровка описывает экземпляр, и там, где измерение есть, оно
заменяет номинал. Компенсация действует только при замкнутом реле 17 и
источнике `dac`; уровень парковки ЦАП — это нуль компенсации, а не отсчёт без
неё.

### Историческая справка: расхождение `Kv` (`2.5` против `3.0534`)

Усиление бустера вышло из модели этого усилителя: `V_out` считается от выхода
инструментального усилителя, а каким образом источник выхода получил сообщаемые
им вольты — не забота этого пакета. Расхождение `2.5` против `3.0534` относится
поэтому к тракту усилителя напряжения и записано там.

`BENCH_DEFAULTS.k_v` эта модель больше не читает: `k_v`, `V0` и `null(Rf, G)`
принадлежат прежней форме `current_model.py` и остаются здесь только как запись
стендовой подгонки 2026-12-01.
