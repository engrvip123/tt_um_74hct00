## How it works

This project is an open-source silicon implementation of **quad
2-input NAND** on the GlobalFoundries **gf180mcuD** process, operating from a
**3.3 V** supply. Each NAND gate presents a TTL-compatible input window
(VIL,max = 0.8 V, VIH,min = 2.0 V) and is sized for
**±4 mA** drive at the output.

The HCT input behaviour is realised through a skewed-inverter / NOR2 /
output-buffer chain rather than a plain CMOS NAND topology:

```
nand2_hct  =  inv_skewed (A) ─┐
              inv_skewed (B) ─┴─►  nor2  ──►  inv_out  ──►  Y
```

The four NAND gates share a common VDD/VSS rail pair.
Each gate output is routed to an analog pin in `ua[0..3]` rather than to the
digital pins, allowing VOH and VOL to be measured at
the rated ±4 mA drive without the digital output buffer of the TT pad frame
in series.

Gate 1's A input (A1) is brought out exclusively on the
analog pin `ua[4]` rather than on a digital `ui_in` pin. This bypasses
the TT digital pad buffer entirely and is used for two purposes:
(a) functional drive at 0 V or 3.3 V for the truth-table test, and
(b) a slow DC ramp from 0 V to 3.3 V to characterise the HCT input
window on silicon. A digital `ui_in` pin would otherwise snap any
intermediate voltage to a clean 0 V or 3.3 V at the TT pad buffer's
own CMOS threshold before it ever reached the gate, making the
HCT-window measurement impossible.

## Schematics

The design was captured in **xschem** and simulated in **ngspice**. Per-cell
LVS was performed in KLayout.

Chip-level testbench (`tb_74hct00_top.sch`):

![Chip-level testbench](tb_74hct00_top.png)

Top-level schematic (`74hct00_top.sch`):

![Chip top](74hct00_top.png)

NAND gate (`nand2_hct.sch`):

![NAND gate](nand2_hct.png)

Interior NOR2 (`nor2.sch`):

![Interior NOR2](nor2.png)

## Pinout

Tile input pins mapped to NAND gate inputs:

|Tile pin|Cell pin|
|-|-|
|`ua[4]`|A1 (Gate 1 input A; truth-table drive + HCT-window DC sweep)|
|`ui_in[1]`|B1 (Gate 1 input B)|
|`ui_in[2]`|A2 (Gate 2 input A)|
|`ui_in[3]`|B2 (Gate 2 input B)|
|`ui_in[4]`|A3 (Gate 3 input A)|
|`ui_in[5]`|B3 (Gate 3 input B)|
|`ui_in[6]`|A4 (Gate 4 input A)|
|`ui_in[7]`|B4 (Gate 4 input B)|
|`ui_in[0]`|unused|

Tile output pins mapped to NAND gate outputs:

|Tile pin|Cell pin|
|-|-|
|`ua[0]`|Y1 (Gate 1 output)|
|`ua[1]`|Y2 (Gate 2 output)|
|`ua[2]`|Y3 (Gate 3 output)|
|`ua[3]`|Y4 (Gate 4 output)|

Power pins: `VDPWR` is the 3.3 V supply, `VGND` is ground.

## How to test

The procedure below is a basic functional verification of all four NAND gates.

1. Apply **3.3 V** between `VDPWR` and `VGND`.
2. For each gate *i*, drive the two input pins to either 0 V or 3.3 V
and read the corresponding output Yi on `ua[i−1]`:

   - Gate 1: A1 on `ua[4]`, B1 on `ui_in[1]`
   - Gate 2: A2 on `ui_in[2]`, B2 on `ui_in[3]`
   - Gate 3: A3 on `ui_in[4]`, B3 on `ui_in[5]`
   - Gate 4: A4 on `ui_in[6]`, B4 on `ui_in[7]`

   The output must follow the NAND truth table:

|A|B|Y|
|-|-|-|
|0|0|1|
|0|1|1|
|1|0|1|
|1|1|0|

3. **HCT input-window check.** Apply a slow DC ramp on `ua[4]` from
0 V to 3.3 V while holding B1 (`ui_in[1]`) at 3.3 V.
Observe Y1 on `ua[0]`. The output must remain at logic
high for Vin ≤ 0.8 V and must be at logic low for
Vin ≥ 2.0 V.

## External hardware

* 3.3 V DC power supply (≥ 50 mA capable).
* Digital multimeter for output-voltage measurement.
* (Optional) Variable low-voltage DC source for the HCT input-window check.

## Timing measurement (propagation delay, rise/fall time)

Gate 1 is used for the timing measurement. Same can be checked on other gates.

1. Apply 3.3 V between `VDPWR` and `VGND`. Hold B1 (`ui_in[1]`) at 3.3 V.
2. Drive A1 (`ua[4]`) with a 0 V to 3.3 V square wave at approximately
100 kHz.
3. Connect scope channel 1 to A1 (`ua[4]`) and channel 2 to Y1 (`ua[0]`).
Use 10x probes with short ground leads, a scope bandwidth of at least
200 MHz, 10–20 ns/div, and trigger on A1 at 1.65 V.
4. Capture the rising and the falling input edge, and save each capture
as CSV (time, A1, Y1).
5. Record:
   - tPHL and tPLH, from A1 at 50 % to Y1 at 50 %
   - Y1 rise and fall times (10–90 %)
   - A1 rise and fall times (10–90 %)
   - supply voltage VDD

Expected values (simulation, typical corner, 50 pF load): tPHL ≈ 8.5 ns,
tPLH ≈ 10.5 ns. 