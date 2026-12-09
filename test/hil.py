#!/usr/bin/env python3
"""
Hardware-in-the-loop bring-up for tt_um_74hct00 (quad 2-input NAND, HCT inputs).

Bench:
  - TT demoboard with RP2350, Tiny Tapeout MicroPython SDK. Drives ui_in[7:1].
  - Keysight HD304MSO on the LAN. CH1 10x probe, DC, 1 MOhm: the output under test.
  - Digilent Analog Discovery 3 (WaveForms SDK, libdwf):
      W1  sets A1 (ua[4], PCB pin V) to a DC voltage, stepped 0 -> 3.3 -> 0 V
      1+  measures A1 at pin V (1- to GND)

Wiring (one gate at a time; the script stops and tells you where to move CH1):
  AD3 W1 (yellow) and 1+ (orange)  -> PCB pin V  (ua[4] = A1)
  AD3 GND (black) and 1- (orange/white) -> demoboard GND
  Keysight CH1 -> PCB pin X/W/T/U (Y1/Y2/Y3/Y4), ground clip on demoboard GND

What it measures (outputs unloaded, scope 1 MOhm):
  Gates 2-4: all four input combinations from ui_in, output voltage on CH1.
  Gate 1:    truth table with A1 = 0 / 3.3 V from the AD3,
             B1=0: Y1 stays high over a 0..3.3 V sweep of A1,
             B1=1: quasi-static transfer curve Y1(A1), stepped up then down,
                   giving the rising/falling switching thresholds.

Results go to test/results/hil_results.json and test/results/gate1_*.csv.
Make the report with test/report.py.

Run:
  env -u PYTHONHOME -u PYTHONPATH <venv>/bin/python test/hil.py [--gates 1,2,3,4]
"""

import argparse
import ctypes
import glob
import datetime
import json
import os
import subprocess
import sys
import time

import numpy as np
import pyvisa

SCOPE_RESOURCE = os.environ.get("SCOPE_RESOURCE", "TCPIP0::192.168.50.11::inst0::INSTR")
_boards = sorted(glob.glob("/dev/serial/by-id/usb-MicroPython_Board*"))
MPREMOTE_DEV = os.environ.get("MPREMOTE_DEV", _boards[0] if len(_boards) == 1 else "auto")
HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "results")

# Pass limits (unloaded outputs)
VOH_MIN = 3.0          # V
VOL_MAX = 0.3          # V
VIL_MAX = 0.8          # V, HCT
VIH_MIN = 2.0          # V, HCT
VDD = 3.3
SETTLE_S = 0.3
SWEEP_STEP = 0.02      # V, B1=1 transfer curve
COARSE_STEP = 0.1      # V, B1=0 check

# gate -> (A ui_in bit or None for ua[4], B ui_in bit, output pin)
GATES = {
    1: (None, 1, "ua[0] (PCB pin X)"),
    2: (2, 3, "ua[1] (PCB pin W)"),
    3: (4, 5, "ua[2] (PCB pin T)"),
    4: (6, 7, "ua[3] (PCB pin U)"),
}

BOILERPLATE = [
    "import gc",
    "gc.threshold(10000)",
    "from ttboard.demoboard import DemoBoard",
    "from ttboard.boot.demoboard_detect import DemoboardDetect",
    "DemoboardDetect.probe()",
    "tt = DemoBoard()",
    "tt.shuttle.tt_um_74hct00.enable()",
]


# ── RP2350 ────────────────────────────────────────────────────────────────────

def _clean_env():
    env = os.environ.copy()
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    return env


def mpremote_exec(code):
    mp = os.path.join(os.path.dirname(sys.executable), "mpremote")
    args = [mp if os.path.exists(mp) else "mpremote"]
    if MPREMOTE_DEV != "auto":
        args += ["connect", MPREMOTE_DEV]
    r = subprocess.run(args + ["exec", code], capture_output=True, text=True,
                       timeout=60, env=_clean_env())
    if r.returncode != 0:
        raise RuntimeError(f"mpremote failed (rc={r.returncode})\n{r.stdout}\n{r.stderr}")
    return r.stdout.strip()


def set_ui_in(value):
    """Enable the project and drive ui_in[7:0] (bit 0 unused, held 0)."""
    lines = BOILERPLATE + [f"tt.ui_in[{b}] = {(value >> b) & 1}" for b in range(8)]
    lines.append("print('SHUTTLE', getattr(tt.shuttle, 'run', '?'))")
    out = mpremote_exec("\n".join(lines))
    for line in out.splitlines():
        if line.startswith("SHUTTLE"):
            return line.split()[-1]
    return "?"


def ui_value(gate, a, b):
    abit, bbit, _ = GATES[gate]
    v = 0
    if abit is not None and a:
        v |= 1 << abit
    if b:
        v |= 1 << bbit
    return v


# ── Analog Discovery 3 ────────────────────────────────────────────────────────

class AD3:
    def __init__(self):
        self.dwf = ctypes.cdll.LoadLibrary("libdwf.so")
        self.h = ctypes.c_int()
        self.dwf.FDwfDeviceOpen(ctypes.c_int(-1), ctypes.byref(self.h))
        if self.h.value == 0:
            msg = ctypes.create_string_buffer(512)
            self.dwf.FDwfGetLastErrorMsg(msg)
            raise RuntimeError(f"AD3 not opened: {msg.value.decode()}")
        name = ctypes.create_string_buffer(64)
        self.dwf.FDwfEnumDeviceName(ctypes.c_int(0), name)
        self.name = name.value.decode()
        d = self.dwf
        h = self.h
        # W1: DC
        d.FDwfAnalogOutNodeEnableSet(h, ctypes.c_int(0), ctypes.c_int(0), ctypes.c_int(1))
        d.FDwfAnalogOutNodeFunctionSet(h, ctypes.c_int(0), ctypes.c_int(0), ctypes.c_ubyte(0))
        # scope ch1: 5 V peak-to-peak range centred on 1.65 V (-0.85..4.15 V),
        # the high-resolution range; sample mode
        d.FDwfAnalogInChannelEnableSet(h, ctypes.c_int(0), ctypes.c_int(1))
        d.FDwfAnalogInChannelRangeSet(h, ctypes.c_int(0), ctypes.c_double(5.0))
        d.FDwfAnalogInChannelOffsetSet(h, ctypes.c_int(0), ctypes.c_double(1.65))
        d.FDwfAnalogInConfigure(h, ctypes.c_int(1), ctypes.c_int(0))
        self.set_v(0.0)

    def set_v(self, v):
        v = min(max(v, 0.0), VDD)            # never outside the rails
        self.dwf.FDwfAnalogOutNodeOffsetSet(self.h, ctypes.c_int(0), ctypes.c_int(0),
                                            ctypes.c_double(v))
        self.dwf.FDwfAnalogOutConfigure(self.h, ctypes.c_int(0), ctypes.c_int(1))

    def read_v(self, n=16):
        acc = 0.0
        v = ctypes.c_double()
        for _ in range(n):
            self.dwf.FDwfAnalogInStatus(self.h, ctypes.c_int(0), None)
            self.dwf.FDwfAnalogInStatusSample(self.h, ctypes.c_int(0), ctypes.byref(v))
            acc += v.value
        return acc / n

    def close(self):
        self.set_v(0.0)
        self.dwf.FDwfDeviceClose(self.h)


# ── Keysight ──────────────────────────────────────────────────────────────────

class Scope:
    def __init__(self, resource):
        self.rm = pyvisa.ResourceManager()
        self.s = self.rm.open_resource(resource)
        self.s.timeout = 10000
        self.s.write("*CLS")
        self.idn = self.s.query("*IDN?").strip()

    def w(self, cmd):
        self.s.write(cmd)

    def q(self, cmd):
        return self.s.query(cmd).strip()

    def setup(self):
        self.w(":CHANnel1:DISPlay ON")
        self.w(":CHANnel1:COUPling DC")
        self.w(":CHANnel1:IMPedance ONEMeg")
        self.w(":CHANnel1:SCALe 0.5")
        self.w(":CHANnel1:OFFSet 1.65")
        self.w(":TRIGger:SWEep AUTO")
        self.w(":ACQuire:TYPE NORMal")
        self.w(":TIMebase:SCALe 100e-6")
        self.w(":RUN")

    def vout(self):
        """Fresh acquisition, then mean / min / max of CH1."""
        self.w(":DIGitize CHANnel1")
        self.q("*OPC?")
        r = []
        for m in ("VAVerage", "VMIN", "VMAX"):
            v = float(self.q(f":MEASure:{m}? CHANnel1"))
            if abs(v) > 1e30:
                raise RuntimeError(f"no valid {m} on CH1: check the probe")
            r.append(v)
        return r

    def run(self):
        self.w(":RUN")


# ── main ──────────────────────────────────────────────────────────────────────

def prompt(msg, auto):
    print("\n" + msg, flush=True)
    if not auto:
        input("  press Enter when ready... ")


def crossings(vin, vout, mid):
    xs = []
    for i in range(1, len(vout)):
        if (vout[i - 1] - mid) * (vout[i] - mid) <= 0 and vout[i] != vout[i - 1]:
            f = (mid - vout[i - 1]) / (vout[i] - vout[i - 1])
            xs.append(float(vin[i - 1] + f * (vin[i] - vin[i - 1])))
    return xs


def sweep(ad3, scope, levels):
    rows = []
    for v in levels:
        ad3.set_v(v)
        time.sleep(0.02)
        a = ad3.read_v()
        y, _, _ = scope.vout()
        rows.append((v, a, y))
    return np.array(rows)


def test_gate1(ad3, scope, gr):
    tt = []
    for a in (0, 1):
        ad3.set_v(VDD if a else 0.0)
        for b in (0, 1):
            set_ui_in(ui_value(1, a, b))
            time.sleep(SETTLE_S)
            va = ad3.read_v()
            v, vmin, vmax = scope.vout()
            expect = 0 if (a and b) else 1
            ok = (vmin >= VOH_MIN) if expect else (vmax <= VOL_MAX)
            tt.append(dict(a=a, b=b, va=va, v=v, vmin=vmin, vmax=vmax, expect=expect, pass_=ok))
            print(f"  A1={a} ({va:.3f} V) B1={b}: Y1 = {v:.3f} V expect {expect} "
                  f"{'OK' if ok else 'FAIL'}", flush=True)
    gr["truth"] = sorted(tt, key=lambda t: (t["a"], t["b"]))

    # B1 = 0: Y1 must stay high whatever A1 does
    set_ui_in(ui_value(1, 0, 0))
    up = np.round(np.arange(0, VDD + 1e-9, COARSE_STEP), 3)
    d0 = sweep(ad3, scope, up)
    np.savetxt(os.path.join(OUT_DIR, "gate1_b0.csv"), d0, delimiter=",",
               header="set_v,a1_v,y1_v", comments="")
    y_min = float(d0[:, 2].min())
    ok0 = y_min >= VOH_MIN
    gr["b0_sweep"] = dict(a_min=float(d0[:, 1].min()), a_max=float(d0[:, 1].max()),
                          y_min=y_min, pass_=ok0)
    print(f"  B1=0, A1 {d0[:,1].min():.2f}..{d0[:,1].max():.2f} V: Y1 min {y_min:.3f} V "
          f"{'OK' if ok0 else 'FAIL'}", flush=True)

    # B1 = 1: transfer curve, up then down
    set_ui_in(ui_value(1, 0, 1))
    up = np.round(np.arange(0, VDD + 1e-9, SWEEP_STEP), 3)
    print(f"  B1=1 transfer curve, {2*len(up)} points...", flush=True)
    du = sweep(ad3, scope, up)
    dd = sweep(ad3, scope, up[::-1])
    ad3.set_v(0.0)
    for name, d in (("up", du), ("down", dd)):
        np.savetxt(os.path.join(OUT_DIR, f"gate1_b1_{name}.csv"), d, delimiter=",",
                   header="set_v,a1_v,y1_v", comments="")
    allv = np.vstack([du, dd])
    vhigh = float(np.median(allv[allv[:, 1] <= VIL_MAX, 2]))
    vlow = float(np.median(allv[allv[:, 1] >= VIH_MIN, 2]))
    mid = (vhigh + vlow) / 2
    xr = crossings(du[:, 1], du[:, 2], mid)
    xf = crossings(dd[:, 1], dd[:, 2], mid)
    vt_r = xr[0] if xr else float("nan")
    vt_f = xf[0] if xf else float("nan")
    voh = float(allv[allv[:, 1] <= VIL_MAX, 2].min())
    vol = float(allv[allv[:, 1] >= VIH_MIN, 2].max())
    ok = (voh >= VOH_MIN and vol <= VOL_MAX and len(xr) == 1 and len(xf) == 1 and
          VIL_MAX < vt_r < VIH_MIN and VIL_MAX < vt_f < VIH_MIN)
    gr["sweep"] = dict(step=SWEEP_STEP, y_mid=mid, vt_rising=vt_r, vt_falling=vt_f,
                       n_cross_rising=len(xr), n_cross_falling=len(xf),
                       voh_at_vil=voh, vol_at_vih=vol, pass_=ok)
    print(f"    Vtrip rising {vt_r:.3f} V, falling {vt_f:.3f} V, "
          f"hysteresis {1e3*(vt_r-vt_f):.0f} mV", flush=True)
    print(f"    Y1 min for A1<={VIL_MAX} V: {voh:.3f} V, Y1 max for A1>={VIH_MIN} V: "
          f"{vol:.3f} V  {'OK' if ok else 'FAIL'}", flush=True)
    return ok0 and ok


def test_gate(g, scope, gr):
    tt = []
    for a in (0, 1):
        for b in (0, 1):
            set_ui_in(ui_value(g, a, b))
            time.sleep(SETTLE_S)
            v, vmin, vmax = scope.vout()
            expect = 0 if (a and b) else 1
            ok = (vmin >= VOH_MIN) if expect else (vmax <= VOL_MAX)
            tt.append(dict(a=a, b=b, v=v, vmin=vmin, vmax=vmax, expect=expect, pass_=ok))
            print(f"  A{g}={a} B{g}={b}: Y{g} = {v:.3f} V (min {vmin:.3f}, max {vmax:.3f}) "
                  f"expect {expect} {'OK' if ok else 'FAIL'}", flush=True)
    gr["truth"] = tt
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gates", default="1,2,3,4")
    ap.add_argument("--yes", action="store_true", help="don't pause between gates")
    args = ap.parse_args()
    gates = [int(g) for g in args.gates.split(",")]
    os.makedirs(OUT_DIR, exist_ok=True)

    scope = Scope(SCOPE_RESOURCE)
    print(f"Scope: {scope.idn}", flush=True)
    scope.setup()
    ad3 = AD3()
    print(f"AD3: {ad3.name}", flush=True)

    res_path = os.path.join(OUT_DIR, "hil_results.json")
    results = json.load(open(res_path)) if os.path.exists(res_path) else {}
    results.update({
        "date": datetime.date.today().isoformat(),
        "scope": scope.idn,
        "source": f"Digilent {ad3.name}, W1 DC, read back on 1+",
        "limits": dict(VOH_MIN=VOH_MIN, VOL_MAX=VOL_MAX, VIL_MAX=VIL_MAX, VIH_MIN=VIH_MIN),
    })
    results.setdefault("gates", {})

    try:
        results["shuttle"] = set_ui_in(0)
        print(f"Shuttle: {results['shuttle']}", flush=True)
        for g in gates:
            _, _, pin = GATES[g]
            prompt(f"Gate {g}: Keysight CH1 on {pin} = Y{g}.", args.yes)
            gr = {"pin": pin}
            extra = test_gate1(ad3, scope, gr) if g == 1 else test_gate(g, scope, gr)
            gr["pass_"] = extra and all(t["pass_"] for t in gr["truth"])
            results["gates"][str(g)] = gr
            json.dump(results, open(res_path, "w"), indent=2)
            print(f"  gate {g}: {'PASS' if gr['pass_'] else 'FAIL'}", flush=True)
        set_ui_in(0)
    finally:
        ad3.close()
        scope.run()

    done = {g: results["gates"].get(str(g), {}).get("pass_") for g in (1, 2, 3, 4)}
    print(f"\nResults so far: {done}  -> {res_path}")
    sys.exit(0 if all(done[g] for g in gates) else 1)


if __name__ == "__main__":
    main()
