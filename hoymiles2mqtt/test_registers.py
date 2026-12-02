#!/usr/bin/env python3
"""Self-check for registers.py and the FC16 path in hoymiles_hit.py.

Runs against a fake DTS-WL-G3 on localhost (real sockets, real Modbus TCP
framing): no inverter needed, no dependencies. `python3 test_registers.py`
"""
import os
import socketserver
import struct
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hoymiles_hit import ModbusError, ModbusTCP, read_live  # noqa: E402
import registers as R  # noqa: E402


class FakeStick(socketserver.BaseRequestHandler):
    """One transaction per connection, silent close on unknown ranges -- like the stick."""
    input = {}
    holding = {}

    def handle(self):
        head = self.request.recv(7)
        tid, _, length, unit = struct.unpack(">HHHB", head)
        pdu = self.request.recv(length - 1)
        fc, start, count = struct.unpack(">BHH", pdu[:5])
        if fc == 16:
            values = struct.unpack(f">{count}H", pdu[6:6 + 2 * count])
            if any(a not in self.holding for a in range(start, start + count)):
                return
            for i, v in enumerate(values):
                self.holding[start + i] = v
            body = struct.pack(">BBHH", unit, fc, start, count)
        else:
            space = self.input if fc == 4 else self.holding
            if any(a not in space for a in range(start, start + count)):
                return  # the stick just goes quiet
            words = [space[a] for a in range(start, start + count)]
            body = struct.pack(f">BBB{count}H", unit, fc, 2 * count, *words)
        self.request.sendall(struct.pack(">HHH", tid, 0, len(body)) + body)


def serve():
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), FakeStick)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def expect_reject(key, value, current=None, contains=""):
    try:
        R.encode_write(key, value, current)
    except R.WriteRejected as exc:
        assert contains in str(exc), (key, value, str(exc))
        return
    raise AssertionError(f"{key}={value!r} should have been rejected")


def main():
    # --- catalog sanity ---------------------------------------------------
    assert len(R.CATALOG) > 330, len(R.CATALOG)
    assert R.BY_KEY["3v3_aux"].addr == 118 and R.BY_KEY["5v_aux"].addr == 117
    assert "2056" in R.BY_KEY["gen_energy_total"].doc
    for fc, start, count in R.build_plan():
        assert 0 < count <= 100, (fc, start, count)
    for r in R.CATALOG:  # no register straddles two reads
        if not R.is_synthetic(r):
            n = R.WSIZE[r.dtype]
            assert any(fc == R.fc_of(r) and s <= r.addr and r.addr + n <= s + c
                       for fc, s, c in R.build_plan()), r.key

    # --- decoding ---------------------------------------------------------
    assert R.decode([0xFFFF], "I16") == -1
    assert R.decode([0xFFFF, 0xFF38], "I32") == -200
    assert R.decode([0xFF38, 0xFFFF], "I32R") == -200
    assert R.decode([1234], "U16", 10) == 123.4
    assert R.decode([0x00AB, 0xCDEF, 0, 1], "U64") == "00ABCDEF00000001"
    assert R.display(R.BY_KEY["ems_mode"], 4) == "Grid charge"
    assert R.display(R.BY_KEY["battery_faults"], 0) == "OK"

    # --- write validation -------------------------------------------------
    cur = {"min_soc": 10, "max_soc": 95}
    reg, words = R.encode_write("min_soc", "20", cur)
    assert (reg.addr, words) == (309, [20])
    assert R.encode_write("battery_max_charge_power", 55.5, cur)[1] == [555]
    assert R.encode_write("ems_mode", "grid charge")[1] == [4]
    assert R.encode_write("ems_mode", "3")[1] == [3]
    expect_reject("min_soc", 101, cur, "outside")
    expect_reject("min_soc", 95, cur, "below max_soc")
    expect_reject("max_soc", 10, cur, "below max_soc")
    expect_reject("min_soc", "12.5", cur, "resolution")
    expect_reject("battery_max_charge_power", 55.55, cur, "resolution")
    expect_reject("min_soc", "nan", cur, "finite")
    expect_reject("min_soc", "abc", cur, "not a number")
    expect_reject("ems_mode", "Turbo", None, "not one of")
    expect_reject("ems_backup_soc", 5, cur, "window")
    expect_reject("gcf_export_limit", 50, cur, "not a writable")
    expect_reject("battery_type_setting", 1, cur, "not a writable")

    # --- scan parsing -----------------------------------------------------
    assert R.parse_scan("3:4103-4200") == (3, 4103, 4200)
    assert R.parse_scan("FC4: 0x100 - 0x1ff") == (4, 256, 511)
    assert R.parse_scan("0100") == (4, 100, 100)
    assert R.parse_scan("200-100") == (4, 100, 200)
    for bad in ("5:1-2", "abc", "4:0-5000", "3:70000"):
        try:
            R.parse_scan(bad)
        except ValueError:
            continue
        raise AssertionError(f"parse_scan({bad!r}) should fail")

    # --- against a fake stick ---------------------------------------------
    srv = serve()
    host, port = srv.server_address
    FakeStick.input = {a: 0 for a in range(0, 370)}
    FakeStick.input.update({a: 0 for a in range(1800, 1924)})
    FakeStick.input.update({a: 0 for a in range(2000, 2246)})
    FakeStick.input.update({a: 0 for a in range(30000, 30030)})
    FakeStick.input.update({46: 532, 48: 0xFFFF, 49: 0xFC18, 0x3A: 4100, 0xC0: 0, 0xC1: 1500,
                            0x9F: 77, 1910: 0x7FFF, 30020: 77})
    FakeStick.holding = {a: 0 for r in (range(258, 260), range(303, 312), range(323, 325),
                                        range(3001, 3002), range(3016, 3017), range(4100, 4103),
                                        range(4300, 4307), range(6048, 6050)) for a in r}
    FakeStick.holding.update({308: 95, 309: 10})
    mb = ModbusTCP(host, port, timeout=1.0)

    live = read_live(mb)
    assert live["battery"]["voltage_v"] == 53.2, live["battery"]
    assert live["battery"]["current_a"] == -10.0, live["battery"]
    assert live["battery"]["power_w"] == 1500 and live["dc_bus"]["positive_v"] == 410.0

    reader = R.CatalogReader()
    for _ in range(3):  # 1021-1095 and 3200-3224 are not served by this fake
        values, raw = reader.read(mb)
    assert values["battery_soc_ov"] == 77 and raw["min_soc"] == 10
    assert values["battery_soh"] is None, values["battery_soh"]  # 0x7FFF = no data
    assert any(s[1] == 3200 for s in reader.disabled), reader.disabled
    assert not any(s[1] in (0, 1800, 4300) for s in reader.disabled)

    res = R.write_setting(mb, "min_soc", "15", raw)
    assert res["result"] == "written" and FakeStick.holding[309] == 15, res
    assert R.write_setting(mb, "min_soc", 15, raw)["result"] == "unchanged"
    res = R.write_setting(mb, "ems_mode", "Grid discharge", raw)
    assert FakeStick.holding[4300] == 5 and res["value"] == "Grid discharge"

    FakeStick.input.update({a: (a % 7) + 1 for a in range(4000, 4010)})
    del FakeStick.input[4005]
    out = R.scan(mb, 4, 3995, 4020, chunk=10)
    assert out["unreadable"] == ["3995-3999", "4005", "4010-4020"], out
    assert out["nonzero"]["4000"] == 4000 % 7 + 1 and "4006" in out["nonzero"], out
    assert 4000 in out["unknown_nonzero"]
    out = R.scan(mb, 4, 40, 50)
    assert out["known"]["46"] == "bat1_voltage", out

    dead = ModbusTCP("127.0.0.1", 1, timeout=0.5)
    try:
        R.CatalogReader().read(dead)
    except ModbusError:
        pass
    else:
        raise AssertionError("an unreachable stick must raise, not disable spans")

    srv.shutdown()
    print("ok")


if __name__ == "__main__":
    main()
