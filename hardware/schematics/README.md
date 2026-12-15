# Wiring schematics

## ESP32 trap: 2 × 18650 + buck, with solar and the 900 MHz radio

![Wiring schematic](buck_build.png)

[buck_build.svg](buck_build.svg) is the same drawing. Rebuild both with
`/usr/bin/python3 hardware/schematics/buck_build.py` (needs [schemdraw](https://schemdraw.readthedocs.io/)).

It is the as-built 18650 drawer (`build_housing.py --power holder`; 2S holder, HW-155 buck, Freenove
ESP32-S3, two WS2812B strips) plus the two next steps: solar charging and the SX1262 radio. **Neither the
solar side nor the radio has been wired or tested yet** (Dec 2026).

### Parts picked for the solar side

| Part | Pick | Why this one |
|---|---|---|
| Cells | 2 × **Samsung INR18650-35E**, unprotected, flat or button top, from a dealer that sells genuine cells | 3.5 Ah, made for low steady drain, which is all a sleeping trap asks for. 25 Wh in the pair vs ~18.5 Wh for the 2.5 Ah cells in the design report, about a third more days without sun. Unprotected cells are 65 mm and fit the drawer's 2S holder; protected ones are usually ~69 mm and may not |
| Charger | **CN3722 MPPT charger board**, adjustable version, set to 8.4 V | Charges 2S Li-ion from a panel that sits above the pack voltage, tracks the panel's best point (matters for a small panel in a tree), and has a TEMP pin for an NTC. A CN3791 board is 1S only, so it can't charge this pack |
| Protection | **2S protection board with balance**, 3–5 A (HX-2S type) | Cuts off over-discharge and over-charge and keeps the two cells level. The design report's FMEA already calls one required. The charger and the load both go on its P+ / P− pads |
| Panel | **12 V class, 2–3 W** (Vmp ~12–15 V), small enough for the cap roof | The CN3722 is a buck charger, so the panel must sit well above 8.4 V; 5–6 V USB panels won't charge a 2S pack through it. The report's estimate is ~3 Wh a day on today's electronics, and 2 W covers that only in good sun. 3 W gives margin under canopy shade |
| NTC | 10 kΩ B3950, taped between the cells, to the charger's TEMP pin | Li-ion must not charge below 0 °C, and Ithaca has April and October frosts. Set the TEMP divider so charging stops below 0 °C and above ~45 °C (the 35E's charge range) |
| Diode | SS34 Schottky in the panel's + lead | Stops the pack back-feeding the panel at night. Leave it out if the board already has one |
| Fuse, switch | 2 A inline fuse, small toggle switch, after the protection board | A short in the drawer can't draw the cells' full current; the switch cuts power without pulling the drawer |

Why not the other options:

- **LiFePO4 18650s:** 2S is only 6.4 V nominal (5–7.2 V). The LM2596 needs about 1.5 V of headroom above 5 V,
  so the buck would drop out for most of the discharge. The cells also hold only ~1.5 Ah.
- **1S pack + boost:** it works (docs/wiring.md, Option A), but it means a new drawer and replacing the
  buck. The 2S pack fits the printed drawer as it is.
- **Power banks:** the Miady bank switches itself off while the ESP32 sleeps (bench test, Dec 9 2026).

Before connecting the cells, set the CN3722's output to 8.4 V with no battery and measure it. Set its
MPPT divider to the panel's Vmp and its charge current to ≤ 1 A (a 2–3 W panel limits it anyway).

### The radio

The SX1262 module (Waveshare Core1262-HF for the prototype, Ebyte E22-900M22S for the deployed traps) runs
off the ESP32 board's 3.3 V pin, with 100 µF across its supply. Its SPI pins are the ones in camera
firmware 0.4.0's `node_config.example.h` (`HUB_LINK_RADIO`): SCK 47, MOSI 21, MISO 14, NSS 41, BUSY 42,
DIO1 1, RESET 3. They avoid the camera, BOOT (IO0), the LED data pin (IO2) and PSRAM. The whip connects by
u.FL on a 30 cm pigtail, so unplug it before pulling the drawer.

With the camera and radio both fitted, the board has no free ADC pin left for a battery-voltage divider.
Reporting `battery_v` would mean moving one radio pin (RESET is the easiest) or adding an I2C fuel gauge.
