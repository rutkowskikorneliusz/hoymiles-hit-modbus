#!/usr/bin/env python3
"""
Full Hoymiles G3 register map, on top of the live readout in hoymiles_hit.py.

Three sources are merged here (REGISTERS.md in the repo root has the table):

  * the hoymiles-g3-modbus-tcp 0.4.0 catalog, vendored unchanged in
    hoymiles_g3_catalog.py (MIT) -- the backbone: meter, BMS, energy
    counters, fault bitmaps, settings;
  * the Hoymiles "Energy Storage MODBUS Protocol Map V1.5" as transcribed by
    isjo-org/ha-hoymiles-modbus -- the 1021-1095 block, the EV charger block
    3200-3224 and the correct 5 V / 3.3 V aux addresses;
  * this repo's own reverse engineering of the vendor block (0x0000-0x00FF).

What lives here:
  1. CATALOG + CatalogReader: poll every known register in as few
     transactions as the stick allows, decode, compute the derived sums.
  2. encode_write() / write_setting(): the only path to a register write,
     validated (whitelist, range, resolution, cross-field) and read back.
  3. scan(): raw read of an arbitrary range for hunting unknown registers,
     bisecting around the holes that make the stick go silent.
"""

import logging
import math
import re
import time
from dataclasses import replace

from hoymiles_g3_catalog import REGISTERS as G3_REGISTERS, Register, WSIZE as G3_WSIZE
from hoymiles_hit import ModbusError

log = logging.getLogger("hoymiles2mqtt")

WSIZE = dict(G3_WSIZE, U64=4)


def _reg(addr, key, label, dtype="U16", scale=1, unit=None, domain="inverter", doc="", **kw):
    return Register(addr, key, label, dtype, scale, unit, domain=domain, doc=doc, **kw)


# --------------------------------------------------------------------------- #
# catalog = g3 + corrections + additions
# --------------------------------------------------------------------------- #
# g3 labels 118 as "5V Aux"; the V1.5 protocol map has 5 V at 117 and 3.3 V at 118.
_REPLACED = {118}

_DOC = {
    "gen_energy_total": "V1.5 map (isjo) calls 2070 'load energy total'. On G3 it "
                        "reads 0 -- house consumption is load_energy_use (2056).",
    "pv4_voltage": "On 3-MPPT HIT units 36 reads 283-389 and tracks SOC "
                   "(strzempa) -- probably not a PV voltage there.",
    "backup_active_a": "On HIT-10L-G3 81-94 carry the whole house load (sum == 0x00B6, "
                       "matches S-Miles), not only the EPS port.",
}

ADDITIONS = (
    # isjo / V1.5 protocol map
    _reg(117, "5v_aux", "5V Aux Supply", "U16", 100, "V", doc="isjo V1.5"),
    _reg(118, "3v3_aux", "3.3V Aux Supply", "U16", 100, "V", doc="isjo V1.5; g3 calls it 5V"),
    _reg(210, "reconnect_counter", "Grid Reconnect Counter", "U16", 1, "s", doc="isjo V1.5"),

    # strzempa -- vendor block, confirmed or probable on HIT-10L-G3 fw 10502
    _reg(65, "inv_frequency", "Inverter Output Frequency", "U16", 100, "Hz", "ac", "strzempa ✅"),
    _reg(144, "grid_voltage_copy_a", "Phase Voltage A (3rd set)", "U16", 10, "V", "grid", "strzempa 🟡"),
    _reg(145, "grid_voltage_copy_b", "Phase Voltage B (3rd set)", "U16", 10, "V", "grid", "strzempa 🟡"),
    _reg(146, "grid_voltage_copy_c", "Phase Voltage C (3rd set)", "U16", 10, "V", "grid", "strzempa 🟡"),
    _reg(159, "battery_soc_vendor", "Battery SOC (vendor 0x9F)", "U16", 1, "%", "battery", "strzempa ✅ matches S-Miles"),
    _reg(162, "ac_power_secondary", "AC Power Secondary (0xA2)", "U16", 1, "W", "ac", "strzempa: ~0.95 x phase sum, meaning unknown"),
    _reg(164, "battery_energy_candidate", "Battery Energy? (0xA4)", "U16", 1, "Wh", "battery", "strzempa ❓ rises with SOC"),
    _reg(180, "battery_soc_vendor_copy", "Battery SOC copy (vendor 0xB4)", "U16", 1, "%", "battery", "strzempa ✅"),
    _reg(182, "house_load_total", "House Load Total (0xB6)", "I16", 1, "W", "backup", "strzempa ✅ == sum 92-94"),
    _reg(191, "pv_power_vendor", "PV Total Power (0xBF)", "U16", 1, "W", "pv", "strzempa ✅ sum of MPPT +-12 W"),
    _reg(192, "battery_power_dc", "Battery Power DC (0xC0:0xC1)", "I32", 1, "W", "battery",
         "strzempa ✅ + discharge / - charge"),
    _reg(194, "inv_active_power_a_32", "Inverter Active Power A (s32 copy)", "I32", 1, "W", "ac", "strzempa 🟡"),
    _reg(196, "inv_active_power_b_32", "Inverter Active Power B (s32 copy)", "I32", 1, "W", "ac", "strzempa 🟡"),
    _reg(198, "inv_active_power_c_32", "Inverter Active Power C (s32 copy)", "I32", 1, "W", "ac", "strzempa 🟡"),
    _reg(215, "grid_voltage_copy2_a", "Phase Voltage A (4th set)", "U16", 10, "V", "grid", "strzempa 🟡"),
    _reg(216, "grid_voltage_copy2_b", "Phase Voltage B (4th set)", "U16", 10, "V", "grid", "strzempa 🟡"),
    _reg(217, "grid_voltage_copy2_c", "Phase Voltage C (4th set)", "U16", 10, "V", "grid", "strzempa 🟡"),
    _reg(218, "grid_frequency_copy", "Grid Frequency (copy)", "U16", 100, "Hz", "grid", "strzempa 🟡"),

    # isjo / V1.5 -- 1000 block (G1/G2 layout, G3 answers it too; g3 detect() reads 1000-1122)
    _reg(1021, "bat_type_v15", "Battery Type (V1.5)", "U16", domain="battery", doc="isjo V1.5",
         enum={0: "None", 1: "Li-ion", 2: "Lead-Acid"}),
    _reg(1022, "bms_link_status_v15", "BMS Link Status (V1.5)", "U16", domain="battery", doc="isjo V1.5",
         enum={0: "Fail", 1: "OK"}),
    _reg(1023, "bms_fault_code_v15", "BMS Fault Code (V1.5)", "U16", domain="battery", doc="isjo V1.5"),
    _reg(1024, "battery_capacity_v15", "Battery Capacity (V1.5)", "U16", 10, "kWh", "battery", "isjo V1.5"),
    _reg(1025, "battery_soc_v15", "Battery SOC (V1.5)", "U16", 1, "%", "battery", "isjo V1.5"),
    _reg(1026, "charge_cutoff_voltage_v15", "Charge Cutoff Voltage (V1.5)", "U16", 10, "V", "battery", "isjo V1.5"),
    _reg(1027, "discharge_cutoff_voltage_v15", "Discharge Cutoff Voltage (V1.5)", "U16", 10, "V", "battery", "isjo V1.5"),
    _reg(1028, "max_charge_current_v15", "Max Charge Current (V1.5)", "U16", 100, "A", "battery", "isjo V1.5"),
    _reg(1029, "max_discharge_current_v15", "Max Discharge Current (V1.5)", "U16", 100, "A", "battery", "isjo V1.5"),
    _reg(1046, "grid_meter_link_v15", "Grid Meter Link (V1.5)", "U16", domain="grid_meter", doc="isjo V1.5",
         enum={0: "Fail", 1: "OK"}),
    _reg(1047, "grid_voltage_a_v15", "Grid Voltage A (V1.5)", "U16", 10, "V", "grid_meter", "isjo V1.5"),
    _reg(1048, "grid_voltage_b_v15", "Grid Voltage B (V1.5)", "U16", 10, "V", "grid_meter", "isjo V1.5"),
    _reg(1049, "grid_voltage_c_v15", "Grid Voltage C (V1.5)", "U16", 10, "V", "grid_meter", "isjo V1.5"),
    _reg(1053, "grid_frequency_v15", "Grid Frequency (V1.5)", "U16", 100, "Hz", "grid_meter", "isjo V1.5"),
    _reg(1060, "drm_status_v15", "DRM Status (V1.5)", "U16", domain="grid_meter", doc="isjo V1.5"),
    _reg(1061, "pv_meter_link_v15", "PV Meter Link (V1.5)", "U16", domain="grid_meter", doc="isjo V1.5",
         enum={0: "Fail", 1: "OK"}),
    _reg(1078, "grid_active_power_a_v15", "Grid Active Power A (V1.5)", "I32", 1, "W", "grid_meter", "isjo V1.5"),
    _reg(1080, "grid_active_power_b_v15", "Grid Active Power B (V1.5)", "I32", 1, "W", "grid_meter", "isjo V1.5"),
    _reg(1082, "grid_active_power_c_v15", "Grid Active Power C (V1.5)", "I32", 1, "W", "grid_meter", "isjo V1.5"),
    _reg(1084, "grid_reactive_power_a_v15", "Grid Reactive Power A (V1.5)", "I32", 1, "Var", "grid_meter", "isjo V1.5"),
    _reg(1086, "grid_reactive_power_b_v15", "Grid Reactive Power B (V1.5)", "I32", 1, "Var", "grid_meter", "isjo V1.5"),
    _reg(1088, "grid_reactive_power_c_v15", "Grid Reactive Power C (V1.5)", "I32", 1, "Var", "grid_meter", "isjo V1.5"),
    _reg(1090, "pv_inverter_power_a_v15", "PV Inverter Active Power A (V1.5)", "I32", 1, "W", "grid_meter", "isjo V1.5"),
    _reg(1092, "pv_inverter_power_b_v15", "PV Inverter Active Power B (V1.5)", "I32", 1, "W", "grid_meter", "isjo V1.5"),
    _reg(1094, "pv_inverter_power_c_v15", "PV Inverter Active Power C (V1.5)", "I32", 1, "W", "grid_meter", "isjo V1.5"),

    # isjo / V1.5 -- EV charger (only present with a Hoymiles charger attached)
    _reg(3200, "ev1_online", "EV Charger Online", "U16", domain="ev_charger", doc="isjo V1.5",
         enum={0: "Offline", 1: "Online"}),
    _reg(3201, "ev1_comm_addr", "EV Charger Comm Address", "U16", domain="ev_charger"),
    _reg(3202, "ev1_serial", "EV Charger Serial", "U64", domain="ev_charger", doc="hex"),
    _reg(3206, "ev1_start_mode", "EV Charger Start Mode", "U16", domain="ev_charger", doc="1 = plug and charge"),
    _reg(3207, "ev1_bill_start_mode", "EV Charger Bill Start Mode", "U16", domain="ev_charger"),
    _reg(3208, "ev1_bill_end_mode", "EV Charger Bill End Mode", "U16", domain="ev_charger"),
    _reg(3209, "ev1_sw_version", "EV Charger Software Version", "U16", domain="ev_charger"),
    _reg(3210, "ev1_type", "EV Charger Type", "U16", domain="ev_charger"),
    _reg(3211, "ev1_min_charge_power", "EV Charger Min Charge Power", "U16", 10, "kW", "ev_charger"),
    _reg(3212, "ev1_status", "EV Charger Status", "U16", domain="ev_charger"),
    _reg(3213, "ev1_error_code", "EV Charger Error Code", "U16", domain="ev_charger"),
    _reg(3214, "ev1_rated_power", "EV Charger Rated Power", "U16", domain="ev_charger"),
    _reg(3215, "ev1_real_output_power", "EV Charger Real Output Power", "U16", domain="ev_charger"),
    _reg(3216, "ev1_output_pct_set", "EV Charger Output % Setpoint", "U16", domain="ev_charger"),
    _reg(3217, "ev1_offline_power_limit", "EV Charger Offline Power Limit", "U16", domain="ev_charger"),
    _reg(3218, "ev1_power_setting", "EV Charger Power Setting", "U16", domain="ev_charger"),
    _reg(3219, "ev1_gun_status", "EV Charger Gun Status", "U16", domain="ev_charger"),
    _reg(3220, "ev1_output_voltage", "EV Charger Output Voltage", "U16", 10, "V", "ev_charger"),
    _reg(3221, "ev1_output_current", "EV Charger Output Current", "U16", 10, "A", "ev_charger"),
    _reg(3222, "ev1_output_power", "EV Charger Output Power", "U16", 10, "kW", "ev_charger"),
    _reg(3223, "ev1_output_time", "EV Charger Session Time", "U16", 1, "min", "ev_charger"),
    _reg(3224, "ev1_output_energy", "EV Charger Session Energy", "U16", 10, "kWh", "ev_charger"),
)

CATALOG = tuple(
    replace(r, doc=_DOC[r.key]) if r.key in _DOC else r
    for r in G3_REGISTERS
    if not (r.kind == "input" and r.addr in _REPLACED)
) + ADDITIONS
CATALOG = tuple(sorted(CATALOG, key=lambda r: (r.kind, r.addr)))
BY_KEY = {r.key: r for r in CATALOG}
assert len(BY_KEY) == len(CATALOG), "duplicate register key"


def fc_of(reg):
    return 3 if reg.kind == "holding" else 4


def is_synthetic(reg):
    return bool(reg.source)


# (fc, address) -> key, for every word a register covers. Used by scan() to
# tell known registers from unknown ones.
COVERAGE = {
    (fc_of(r), r.addr + i): r.key
    for r in CATALOG if not is_synthetic(r)
    for i in range(WSIZE[r.dtype])
}


# --------------------------------------------------------------------------- #
# decoding
# --------------------------------------------------------------------------- #
def decode(words, dtype, scale=1):
    if dtype == "U64":
        return "".join(f"{w:04X}" for w in words)
    if dtype in ("U16", "I16"):
        v = words[0]
        if dtype == "I16" and v >= 0x8000:
            v -= 0x10000
    else:
        v = (words[1] << 16 | words[0]) if dtype == "I32R" else (words[0] << 16 | words[1])
        if dtype in ("I32", "I32R") and v >= 0x80000000:
            v -= 0x100000000
    return v if scale == 1 else round(v / scale, 3)


def display(reg, value):
    """Raw decoded value -> what goes into the MQTT JSON."""
    if value is None:
        return None
    if reg.enum is not None:
        return reg.enum.get(value, value)
    if reg.bitmap is not None:
        active = [reg.bitmap.get(bit, f"bit{bit}") for bit in range(32) if value >> bit & 1]
        return ", ".join(active) or "OK"
    if reg.dtype == "H32" and reg.unit is None:  # g3 also uses H32 for plain U32 values
        return f"0x{value:08X}"
    return value


# Words of unmapped gap worth reading through to save a transaction. Input
# gaps are harmless (g3 reads 0-369, 1000-1122, 1800-1923, 2000-2245 whole);
# holding registers only across the small gaps g3 itself reads (303-311).
MAX_GAP = {4: 30, 3: 3}


def build_plan(regs=CATALOG, max_regs=100, max_gap=MAX_GAP):
    """[(fc, start, count)] covering every physical register in `regs`.

    Neighbours at most `max_gap[fc]` words apart share one read; no read
    exceeds `max_regs` (the stick's ceiling) and a multi-word register is
    never split.
    """
    plan = []
    for fc in (4, 3):
        cur = None
        for r in sorted((r for r in regs if fc_of(r) == fc and not is_synthetic(r)),
                        key=lambda r: r.addr):
            end = r.addr + WSIZE[r.dtype]
            if cur and r.addr - cur[1] <= max_gap[fc] and end - cur[0] <= max_regs:
                cur[1] = max(cur[1], end)
            else:
                if cur:
                    plan.append((fc, cur[0], cur[1] - cur[0]))
                cur = [r.addr, end]
        if cur:
            plan.append((fc, cur[0], cur[1] - cur[0]))
    return plan


NO_DATA = 0x7FFF


def decode_all(words, regs=CATALOG):
    """{(fc, addr): word} -> ({key: display value}, {key: raw decoded value})."""
    raw = {}
    for r in regs:
        if is_synthetic(r):
            continue
        fc = fc_of(r)
        ws = [words.get((fc, r.addr + i)) for i in range(WSIZE[r.dtype])]
        if None in ws:
            continue
        # 0x7FFF in a one-word register = "no data" (e.g. BMS block with no
        # BMS answering): publish null, HA shows "unknown" instead of 3276.7
        raw[r.key] = None if WSIZE[r.dtype] == 1 and ws[0] == NO_DATA else decode(ws, r.dtype, r.scale)
    for r in regs:  # derived sums, from whichever components were read
        if is_synthetic(r):
            parts = [raw[k] for k in r.source if raw.get(k) is not None]
            if parts:
                raw[r.key] = sum(parts)
    out = {k: display(BY_KEY[k], v) for k, v in raw.items()}
    return out, raw


class CatalogReader:
    """Polls the catalog; a span that keeps failing is dropped for the session.

    The stick does not answer a range it does not serve -- it just goes
    silent until the timeout -- so a block this inverter lacks (EV charger,
    say) would otherwise cost a timeout on every poll.
    """

    def __init__(self, regs=CATALOG, fail_limit=3, max_regs=100):
        self.regs = regs
        self.plan = build_plan(regs, max_regs=max_regs)
        self.fail_limit = fail_limit
        self.fails = {}
        self.disabled = set()

    def read(self, mb, only_fc=None):
        words, failed = {}, {}
        for span in self.plan:
            fc, start, count = span
            if span in self.disabled or (only_fc and fc != only_fc):
                continue
            try:
                regs = mb.read(fc, start, count)
            except ModbusError as exc:
                failed[span] = exc
                continue
            self.fails[span] = 0
            words.update(((fc, start + i), w) for i, w in enumerate(regs))
        if failed and not words:
            # Nothing answered: the stick is down, not these ranges. Do not let
            # an outage disable the whole catalog.
            raise next(iter(failed.values()))
        for span, exc in failed.items():
            self.fails[span] = self.fails.get(span, 0) + 1
            if self.fails[span] >= self.fail_limit:
                self.disabled.add(span)
                fc, start, count = span
                log.warning("FC%d %d-%d: %d failures in a row, skipping it until restart (%s)",
                            fc, start, start + count - 1, self.fails[span], exc)
        return decode_all(words, self.regs)


# --------------------------------------------------------------------------- #
# writes
# --------------------------------------------------------------------------- #
# The vetted writable set from hoymiles-g3-modbus-tcp (writes.py): bounds in
# engineering units, None = enum (labels only). Nothing outside this table can
# be written -- GCF/export, battery type, topology and command registers stay
# read-only on purpose.
WRITABLE = {
    "battery_max_charge_power": (0, 100),      # 306, % of rated, 0.1 % steps
    "battery_max_discharge_power": (0, 100),   # 307
    "max_soc": (0, 100),                       # 308
    "min_soc": (0, 100),                       # 309
    "low_soc_grid_charge_power": (0, 65535),   # 310, W
    "soc_start_charge_from_grid": (0, 100),    # 311
    "ems_mode": None,                          # 4300
    "ems_self_use_soc": (0, 100),              # 4301
    "ems_backup_soc": (0, 100),                # 4302
    "ems_force_charge_soc": (0, 100),          # 4303
    "ems_max_charge_power": (0, 100),          # 4304, 0.1 % steps
    "ems_force_discharge_soc": (0, 100),       # 4305
    "ems_max_discharge_power": (0, 100),       # 4306, 0.1 % steps
}

# SOC targets that make no sense outside the [min_soc, max_soc] window.
SOC_TARGETS = ("soc_start_charge_from_grid", "ems_self_use_soc", "ems_backup_soc",
               "ems_force_charge_soc", "ems_force_discharge_soc")

_INT_LIMITS = {"U16": (0, 0xFFFF), "I16": (-0x8000, 0x7FFF)}


class WriteRejected(ValueError):
    pass


def _parse(reg, value):
    """MQTT payloads arrive as text; accept numbers and enum labels/codes."""
    if reg.enum is not None:
        text = str(value).strip()
        for code, label in reg.enum.items():
            if text.lower() == label.lower() or text == str(code):
                return code
        raise WriteRejected(f"{reg.key}: '{text}' is not one of {', '.join(reg.enum.values())}")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise WriteRejected(f"{reg.key}: '{value}' is not a number") from None
    if not math.isfinite(number):
        raise WriteRejected(f"{reg.key}: '{value}' is not a finite number")
    return number


def encode_write(key, value, current=None):
    """Validate a write and return (register, words). Raises WriteRejected.

    `current` is the latest decoded catalog ({key: raw value}); it feeds the
    cross-field checks so min_soc can never end up at or above max_soc.
    """
    reg = BY_KEY.get(key)
    if reg is None or key not in WRITABLE or reg.kind != "holding":
        raise WriteRejected(f"{key}: not a writable register "
                            f"(allowed: {', '.join(WRITABLE)})")
    value = _parse(reg, value)
    bounds = WRITABLE[key]
    if bounds is not None:
        lo, hi = bounds
        if not lo <= value <= hi:
            raise WriteRejected(f"{key}: {value:g} is outside {lo:g}..{hi:g} {reg.unit or ''}".rstrip())
        raw = value * reg.scale
        if abs(raw - round(raw)) > 1e-6:
            raise WriteRejected(f"{key}: resolution is {1 / reg.scale:g} {reg.unit or ''}, "
                                f"{value:g} cannot be stored".rstrip())
        raw = int(round(raw))
        _check_consistency(key, value, current or {})
    else:
        raw = value
    lo, hi = _INT_LIMITS[reg.dtype]
    if not lo <= raw <= hi:
        raise WriteRejected(f"{key}: {raw} does not fit {reg.dtype}")
    return reg, [raw & 0xFFFF]


def _check_consistency(key, value, current):
    lo = value if key == "min_soc" else current.get("min_soc")
    hi = value if key == "max_soc" else current.get("max_soc")
    if lo is not None and hi is not None and lo >= hi:
        raise WriteRejected(f"{key}: min_soc ({lo:g}) must stay below max_soc ({hi:g})")
    if key in SOC_TARGETS and lo is not None and hi is not None and not lo <= value <= hi:
        raise WriteRejected(f"{key}: {value:g} % is outside the min_soc..max_soc "
                            f"window ({lo:g}..{hi:g} %)")


def write_setting(mb, key, value, current=None):
    """Validate, write with FC16 and read back. Returns a result dict.

    The register is read first and the write skipped when it already holds the
    value -- settings live in flash, so automations re-sending the same value
    every few minutes should not wear it.
    """
    reg, words = encode_write(key, value, current)
    shown = display(reg, decode(words, reg.dtype, reg.scale))
    before = mb.read(3, reg.addr, len(words))
    result = {"key": key, "address": reg.addr, "value": shown,
              "previous": display(reg, decode(before, reg.dtype, reg.scale))}
    if before == words:
        return dict(result, result="unchanged")
    mb.write(reg.addr, words)
    after = mb.read(3, reg.addr, len(words))
    if after != words:
        raise ModbusError(f"{key}: wrote {words} to {reg.addr} but read back {after}")
    return dict(result, result="written")


# --------------------------------------------------------------------------- #
# scanning unknown ranges
# --------------------------------------------------------------------------- #
MAX_SCAN = 1000
# Plain groups only: Home Assistant also hands this to the browser (JS regex).
SCAN_PATTERN = r"^\s*(?:(?:[fF][cC])?([34])\s*:\s*)?(0x[0-9a-fA-F]+|\d+)\s*(?:-\s*(0x[0-9a-fA-F]+|\d+))?\s*$"
_SCAN_RE = re.compile(SCAN_PATTERN)


def _number(text):
    return int(text, 16) if text.lower().startswith("0x") else int(text)


def parse_scan(text):
    """'4:1000-1100', 'fc3:4103-4200', '0x100-0x1ff' (FC4), '30000' -> (fc, start, end)."""
    m = _SCAN_RE.match(text or "")
    if not m:
        raise ValueError(f"'{text}': expected [fc]3|4:START[-END], e.g. 3:4103-4200")
    fc = int(m.group(1) or 4)
    start = _number(m.group(2))
    end = _number(m.group(3)) if m.group(3) else start
    if end < start:
        start, end = end, start
    if end > 0xFFFF:
        raise ValueError(f"'{text}': addresses stop at 65535")
    if end - start + 1 > MAX_SCAN:
        raise ValueError(f"'{text}': at most {MAX_SCAN} registers per scan")
    return fc, start, end


def scan(mb, fc, start, end, chunk=25, fine=12, budget_s=180):
    """Raw-read fc/start..end and report what answered.

    A chunk that fails is halved. Pieces of up to `fine` registers are dug
    into down to single registers; above that, two failing halves mark the
    whole piece unreadable -- a fully empty range then costs ~3 timeouts per
    chunk instead of one per register, while the edges of a readable block
    are still found register by register.
    """
    t0 = time.monotonic()
    deadline = t0 + budget_s
    values, bad, skipped = {}, [], []

    def probe(a, n):
        try:
            regs = mb.read(fc, a, n)
        except ModbusError:
            return False
        values.update(zip(range(a, a + n), regs))
        return True

    def dig(a, n):  # (a, n) is known to fail
        if n == 1 or time.monotonic() > deadline:
            bad.append((a, a + n - 1))
            return
        halves = ((a, n // 2), (a + n // 2, n - n // 2))
        ok = [probe(*h) for h in halves]
        if not any(ok) and n > fine:
            bad.append((a, a + n - 1))
            return
        for h, good in zip(halves, ok):
            if not good:
                dig(*h)

    for a in range(start, end + 1, chunk):
        if time.monotonic() > deadline:
            skipped.append((a, end))
            break
        n = min(chunk, end + 1 - a)
        if not probe(a, n):
            dig(a, n)

    def ranges(pairs):
        merged = []
        for a, b in sorted(pairs):
            if merged and a <= merged[-1][1] + 1:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        return [f"{a}-{b}" if a != b else str(a) for a, b in merged]

    nonzero = {a: v for a, v in sorted(values.items()) if v}
    known = {str(a): COVERAGE[(fc, a)] for a in nonzero if (fc, a) in COVERAGE}
    unknown = [a for a in nonzero if (fc, a) not in COVERAGE]
    request = f"{fc}:{start}-{end}"
    return {
        "request": request,
        "summary": (f"{request}: {len(values)} read, {len(nonzero)} non-zero, "
                    f"{len(unknown)} unknown non-zero, {sum(b - a + 1 for a, b in bad)} unreadable"),
        "read": len(values),
        "nonzero": {str(a): v for a, v in nonzero.items()},
        "unknown_nonzero": unknown,
        "known": known,
        "unreadable": ranges(bad),
        "not_scanned": ranges(skipped),
        "duration_s": round(time.monotonic() - t0, 1),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
