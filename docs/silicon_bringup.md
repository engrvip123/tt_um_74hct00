# Silicon bring-up

**Silicon proven on ttgf0p3 (design 5), 2026-12-09: all four NAND gates give the correct truth table (output 3.305 V high, within 2 mV of 0 V low, unloaded), and gate 1 switches at 1.32 V, inside the HCT 0.8–2.0 V input window, with no measurable hysteresis. The ±4 mA drive has not been tested.**

## Results

Table I. Output voltage for every input combination. Pass limits, unloaded: high ≥ 3.0 V, low ≤ 0.3 V.

| A | B | Y1 | Y2 | Y3 | Y4 |
|---|---|----|----|----|----|
| 0 | 0 | 3.306 V | 3.305 V | 3.305 V | 3.305 V |
| 0 | 1 | 3.306 V | 3.305 V | 3.305 V | 3.305 V |
| 1 | 0 | 3.306 V | 3.305 V | 3.305 V | 3.305 V |
| 1 | 1 | −0.001 V | −0.002 V | −0.001 V | −0.002 V |

All 16 pass. The values are the mean of one scope capture. The capture minimum and maximum stay within ±50 mV of the mean, which is scope noise.

Table II. Gate 1 input threshold, from a DC sweep of A1 on `ua[4]` with B1 = 1.

| Measurement | Result | Limit |
|---|---|---|
| Switching point, A1 rising | 1.318 V | 0.8–2.0 V |
| Switching point, A1 falling | 1.317 V | 0.8–2.0 V |
| Lowest Y1 with A1 ≤ 0.8 V | 3.306 V | ≥ 3.0 V |
| Highest Y1 with A1 ≥ 2.0 V | −0.001 V | ≤ 0.3 V |
| Lowest Y1 with B1 = 0, A1 swept 0–3.3 V | 3.305 V | ≥ 3.0 V |

![Gate 1 transfer curve](silicon_transfer.png)

Figure 1. Y1 against A1. Left: the full sweep, with the HCT threshold window shaded. Right: the transition, stepped up and then down. The two directions lie on top of each other.

The switching point is where Y1 crosses half way between its high and low levels. The AD3 reads A1 to within about 20 mV, so the threshold is 1.32 V ± 0.02 V. The output goes from fully high to fully low over about 80 mV of input, between 1.29 V and 1.375 V.

## What was not tested

- **Drive at ±4 mA.** All outputs were measured into the scope's 1 MΩ input. The `ua` pins pass through the TT analog mux, which adds series resistance, so a loaded measurement at the pin will read worse than the cell.
- **Input threshold of gates 2–4.** Their inputs come in on `ui_in` through the TT digital input path, which turns any input into a clean 0 or 3.3 V. Only gate 1's A input can be swept.
- **Switching speed.** Only DC levels were measured.
- **ttgf26a.** Only the ttgf0p3 chip has been tested.

## Setup

- Tiny Tapeout demoboard with the RP2350, running the TT MicroPython SDK 3.1.0. It selects the design and drives `ui_in[7:1]`.
- Digilent Analog Discovery 3. W1 sets A1 (PCB pin V, `ua[4]`) to a DC voltage, clamped in software to 0–3.3 V. Scope input 1+ reads it back at pin V.
- Keysight HD304MSO, CH1 with a 10x probe, DC coupled, 1 MΩ, on one output at a time: pin X (Y1), W (Y2), T (Y3), U (Y4).
- All grounds go to the demoboard GND.

## Running the bench

```sh
env -u PYTHONHOME -u PYTHONPATH ../simple-signal-generator/venv/bin/python test/hil.py   # stops before each gate
env -u PYTHONHOME -u PYTHONPATH ../simple-signal-generator/venv/bin/python test/report.py
```

- `test/hil.py` stops before each gate and gives the PCB pin to move CH1 to. Use `--gates 2` to run one gate, and `--yes` to skip the stops.
- The results go to `test/results/`.
- The SDK on the board used for this run had no `/shuttles/ttgf0p3.json`, so it could not select the design by name. The file was copied onto the board from `https://index.tinytapeout.com/ttgf0p3.json`.
- The AD3's input range must be the ±2.5 V range offset to 1.65 V, as `hil.py` sets it. With no offset it saturates at 2.59 V. The ±5 V range reads about 45 mV low.
