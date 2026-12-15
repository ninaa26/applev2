"""Wiring schematic: ESP32 camera trap, 2 x 18650 + buck build, with solar charging and the 900 MHz radio.

Run from anywhere:  /usr/bin/python3 hardware/schematics/buck_build.py   (needs schemdraw >= 0.19)
Writes buck_build.svg and buck_build.png next to this file. Parts and reasons: README.md here.
"""

from pathlib import Path

import schemdraw
import schemdraw.elements as elm
from schemdraw import flow

OUT = Path(__file__).parent
INK = "#2b211b"
POM = "#8f1d21"  # battery / +5 V
SUN = "#b8860b"  # panel side
GREEN = "#5d7a3a"  # signals
BLUE = "#2f5d8a"  # radio SPI
GREY = "#8a7f74"


def ortho(d, p1, p2, xmid, color=INK):
    """Right-angle route: across to xmid, up/down, across to p2."""
    pts = [tuple(p1), (xmid, p1[1]), (xmid, p2[1]), tuple(p2)]
    for a, b in zip(pts, pts[1:]):
        if a != b:
            d += elm.Line().at(a).to(b).color(color)


def pin(name, anchor, side, slot=None):
    return (
        elm.IcPin(name=name, anchorname=anchor, side=side, slot=slot)
        if slot
        else elm.IcPin(name=name, anchorname=anchor, side=side)
    )


def box(pins, w, h, label, loc="top", size=9, pinsize=8):
    """An Ic with its title outside the box and small pin names, always drawn left to right."""
    ic = elm.Ic(pins=pins, w=w, h=h, label=label, lblloc=loc, lblofst=0.25, lblsize=size).right()
    for side in "LRTB":
        ic.side(side, label_size=pinsize)
    return ic


def main():
    d = schemdraw.Drawing(show=False)
    d.config(fontsize=10, unit=2, color=INK)

    # ---------------------------------------------------------------- solar panel -> diode -> charger
    chg = box(
        pins=[
            pin("VIN+", "vp", "left", "2/2"),
            pin("VIN−", "vn", "left", "1/2"),
            pin("BAT+", "bp", "right", "2/2"),
            pin("BAT−", "bn", "right", "1/2"),
            pin("TEMP", "temp", "bottom", "1/2"),
            pin("GND", "gnd", "bottom", "2/2"),
        ],
        w=3.2,
        h=2.4,
        label="CN3722 MPPT solar charger\nset to 8.4 V (2S Li-ion)",
    )
    d += chg.at((6.0, 0)).anchor("center")

    panel = elm.Solar().down(3.0).at((0, 1.5)).color(SUN)
    d += panel
    d += elm.Label().at((-0.9, 0)).label("Solar panel\n12 V class\n2–3 W\non the cap roof", fontsize=9, halign="right")
    d += elm.Label().at((0.35, 1.25)).label("+", fontsize=10, color=SUN)
    d += elm.Line().at(panel.start).to((0, chg.vp[1] + 1.2)).color(SUN)
    sch = (
        elm.Schottky()
        .right(2.2)
        .at((0, chg.vp[1] + 1.2))
        .color(SUN)
        .label("SS34 Schottky\n(no night back-feed)", fontsize=8, loc="top")
    )
    d += sch
    ortho(d, sch.end, chg.vp, sch.end[0] + 0.6, SUN)
    ortho(d, panel.end, chg.vn, 2.9, INK)

    # NTC on the cells: TEMP to the charger's GND
    ntc = elm.Thermistor().down(1.6).at(chg.temp)
    d += ntc
    d += elm.Line().at(ntc.end).to((chg.gnd[0], ntc.end[1]))
    d += elm.Line().at((chg.gnd[0], ntc.end[1])).to(chg.gnd)
    d += (
        elm.Label()
        .at((chg.temp[0] - 0.4, ntc.center[1]))
        .label("10 kΩ NTC (B3950)\ntaped to the cells:\nno charge below 0 °C", fontsize=8, halign="right")
    )

    # ---------------------------------------------------------------- 2S protection board + cells
    bms = box(
        pins=[
            pin("P+", "cp", "left", "2/2"),
            pin("P−", "cn", "left", "1/2"),
            pin("P+", "lp", "right", "2/2"),
            pin("P−", "ln", "right", "1/2"),
            pin("B−", "bm_", "bottom", "1/3"),
            pin("BM", "bmid", "bottom", "2/3"),
            pin("B+", "bpl", "bottom", "3/3"),
        ],
        w=2.8,
        h=2.4,
        label="2S protection board\n3–5 A, with balance",
    )
    d += bms.at((12.4, 0)).anchor("center")
    d += elm.Line().at(chg.bp).to(bms.cp).color(POM)
    d += elm.Line().at(chg.bn).to(bms.cn)

    xs = 16.2  # cell stack
    ytop, ymid, ybot = -3.0, -5.2, -7.4
    c1 = elm.BatteryCell().down().at((xs, ytop)).to((xs, ymid)).color(POM)
    c2 = elm.BatteryCell().down().at((xs, ymid)).to((xs, ybot)).color(POM)
    d += c1
    d += c2
    d += (
        elm.Label()
        .at((xs + 0.9, (ytop + ybot) / 2))
        .label(
            "2 × Samsung INR18650-35E\nunprotected, in series\n7.2 V nom., 3.5 Ah, 25 Wh\n(6.0–8.4 V)\nin the drawer's 2S holder",
            fontsize=9,
            halign="left",
        )
    )
    # B+ : down, across to the stack, down to the top cell
    d += elm.Line().at(bms.bpl).to((bms.bpl[0], -2.0)).color(POM)
    d += elm.Line().at((bms.bpl[0], -2.0)).to((xs, -2.0)).color(POM)
    d += elm.Line().at((xs, -2.0)).to((xs, ytop)).color(POM)
    # BM : to the middle of the stack
    d += elm.Line().at(bms.bmid).to((bms.bmid[0], ymid))
    d += elm.Line().at((bms.bmid[0], ymid)).to((xs, ymid))
    d += elm.Dot().at((xs, ymid))
    # B− : to the bottom of the stack
    d += elm.Line().at(bms.bm_).to((bms.bm_[0], ybot - 0.6))
    d += elm.Line().at((bms.bm_[0], ybot - 0.6)).to((xs, ybot - 0.6))
    d += elm.Line().at((xs, ybot - 0.6)).to((xs, ybot))
    d += (
        elm.Label()
        .at((bms.bm_[0] - 0.3, -3.4))
        .label("B− is not ground:\nthe 0 V net starts\nat the board's P−", fontsize=8, halign="right", color=GREY)
    )

    # ---------------------------------------------------------------- fuse, switch, buck
    buck = box(
        pins=[
            pin("IN+", "ip", "left", "2/2"),
            pin("IN−", "in_", "left", "1/2"),
            pin("OUT+", "op", "right", "2/2"),
            pin("OUT−", "on", "right", "1/2"),
        ],
        w=2.8,
        h=2.4,
        label="HW-155 buck (LM2596)\nset to 5.0 V",
    )
    d += buck.at((22.6, 0)).anchor("center")
    d += elm.Line().at(bms.lp).right(0.4).color(POM)
    d += elm.Fuse().right(1.8).color(POM).label("2 A fuse", fontsize=8, loc="top")
    d += elm.Switch().right(1.8).color(POM).label("power\nswitch", fontsize=8, loc="top")
    d += elm.Line().to(buck.ip).color(POM)
    d += elm.Line().at(bms.ln).to(buck.in_)
    d += (
        elm.Label()
        .at(((bms.lp[0] + buck.ip[0]) / 2, 2.6))
        .label("charger and load both on the P+ / P− pads", fontsize=8, color=GREY)
    )

    # 0 V: buck OUT− to ground
    d += elm.Line().at(buck.on).right(0.5)
    d += elm.Ground()

    # ---------------------------------------------------------------- ESP32
    bottom = [
        ("3V3", "e3v3"),
        ("GND", "egnd2"),
        ("IO47", "e47"),
        ("IO21", "e21"),
        ("IO14", "e14"),
        ("IO41", "e41"),
        ("IO42", "e42"),
        ("IO1", "e1"),
        ("IO3", "e3"),
    ]
    n = len(bottom)
    esp_pins = [
        pin("5V", "e5v", "left", "3/3"),
        pin("GND", "egnd", "left", "2/3"),
        pin("IO0", "eio0", "left", "1/3"),
        pin("CAM", "ecam", "right", "2/2"),
        pin("IO2", "eio2", "right", "1/2"),
        pin("RF", "eant", "top"),
    ]
    esp_pins += [pin(nm, an, "bottom", f"{i + 1}/{n}") for i, (nm, an) in enumerate(bottom)]
    esp = box(esp_pins, w=16.0, h=3.6, label="Freenove ESP32-S3\nWROOM CAM (8 MB PSRAM)", loc="center", size=10)
    d += esp.at((35.6, 0.4)).anchor("center")

    xa = buck.op[0] + 1.2  # +5 V tap
    d += elm.Line().at(buck.op).to((xa, buck.op[1])).color(POM)
    d += elm.Dot().at((xa, buck.op[1])).color(POM)
    ortho(d, (xa, buck.op[1]), esp.e5v, xa, POM)
    d += elm.Line().at(esp.egnd).left(0.6)
    d += elm.Ground()
    d += elm.Line().at(esp.eio0).left(1.5)
    btn = elm.Button().down(1.3)
    d += btn
    d += elm.Ground()
    d += elm.Label().at((btn.center[0] - 0.5, btn.center[1])).label("BOOT\n(set up,\npair)", fontsize=8, halign="right")
    d += elm.Antenna().at(esp.eant).label("2.4 GHz Wi-Fi\n(hub in range)", loc="right", fontsize=9)

    # ---------------------------------------------------------------- 900 MHz radio under the ESP32
    rnames = ["3V3", "GND", "SCK", "MOSI", "MISO", "NSS", "BUSY", "DIO1", "RESET"]
    rad = box(
        pins=[pin(nm, f"r{i}", "top", f"{i + 1}/{n}") for i, nm in enumerate(rnames)] + [pin("ANT", "rant", "right")],
        w=16.0,
        h=2.0,
        label="SX1262 900 MHz radio (FSK, RadioLib)\nWaveshare Core1262-HF (prototype) or Ebyte E22-900M22S",
        loc="bottom",
    )
    d += rad.at((35.6, -6.6)).anchor("center")
    for i, (_, an) in enumerate(bottom):
        col = POM if i == 0 else INK if i == 1 else BLUE
        d += elm.Line().at(getattr(esp, an)).to(getattr(rad, f"r{i}")).color(col)
    # 100 uF across the radio supply
    yc = (esp.e3v3[1] + rad.r0[1]) / 2 + 0.3
    d += elm.Dot().at((esp.e3v3[0], yc)).color(POM)
    d += elm.Line().at((esp.e3v3[0], yc)).left(1.2).color(POM)
    cap = elm.Capacitor(polar=True).down(1.4).label("100 µF", loc="bottom", fontsize=8)
    d += cap
    d += elm.Ground()
    d += elm.Line().at(rad.rant).right(1.0)
    d += elm.Antenna().label("915 MHz whip\n(u.FL, 30 cm\npigtail)", loc="right", fontsize=9)
    d += (
        elm.Label()
        .at((35.6, -10.2))
        .label(
            "3.3 V from the ESP32's own regulator (≈120 mA on transmit). Pins from node_config.example.h (HUB_LINK_RADIO);\n"
            "they stay clear of the camera (IO4–13, 15–18), BOOT (IO0), LED data (IO2) and PSRAM (IO35–37).",
            fontsize=8,
            color=GREY,
        )
    )

    # ---------------------------------------------------------------- camera + LED strips
    cam = flow.Box(w=4.2, h=1.8).label("OV5640 camera, 120° lens\nlens down, 147 mm\nabove the card", fontsize=9)
    d += cam.right().at((48.6, 4.4)).anchor("center")
    ortho(d, esp.ecam, cam.W, esp.ecam[0] + 2.6, GREEN)
    d += (
        elm.Label()
        .at((esp.ecam[0] + 2.8, (esp.ecam[1] + cam.W[1]) / 2 - 0.6))
        .label("24-pin FPC", fontsize=8, halign="left")
    )

    def strip(x, name):
        s = box(
            [pin("DIN", "din", "left"), pin("+5V", "v", "bottom", "1/2"), pin("GND", "g", "bottom", "2/2")],
            w=3.4,
            h=1.6,
            label=name,
        )
        d.add(s.at((x, -2.6)).anchor("center"))
        return s

    s1 = strip(47.0, "LED strip, right\nWS2812B ×16")
    s2 = strip(52.6, "LED strip, left\nWS2812B ×16")
    xd = esp.eio2[0] + 1.6
    d += elm.Line().at(esp.eio2).to((xd, esp.eio2[1])).color(GREEN)
    d += elm.Line().at((xd, esp.eio2[1])).to((xd, s1.din[1])).color(GREEN)
    d += elm.Line().at((xd, s1.din[1])).to(s1.din).color(GREEN)
    ybr = -1.1
    d += elm.Dot().at((xd, ybr)).color(GREEN)
    xg2 = s2.din[0] - 0.6
    d += elm.Line().at((xd, ybr)).to((xg2, ybr)).color(GREEN)
    d += elm.Line().at((xg2, ybr)).to((xg2, s2.din[1])).color(GREEN)
    d += elm.Line().at((xg2, s2.din[1])).to(s2.din).color(GREEN)
    d += elm.Label().at((xd + 0.2, esp.eio2[1] - 0.35)).label("LED data, in parallel", fontsize=8, halign="left")
    for s in (s1, s2):
        d += elm.Line().at(s.g).down(0.4)
        d += elm.Ground()
    # +5 V to the strips straight from the buck, under everything
    ybus = -11.6
    d += elm.Line().at((xa, buck.op[1])).to((xa, ybus)).color(POM)
    d += elm.Line().at((xa, ybus)).to((s2.v[0], ybus)).color(POM)
    for s in (s1, s2):
        d += elm.Line().at((s.v[0], ybus)).to(s.v).color(POM)
    d += elm.Dot().at((s1.v[0], ybus)).color(POM)
    d += (
        elm.Label()
        .at(((xa + s2.v[0]) / 2, ybus - 0.45))
        .label("+5 V to the LEDs goes straight from the buck, not through the ESP32 board", fontsize=8, color=GREY)
    )

    d.save(str(OUT / "buck_build.svg"))
    d.save(str(OUT / "buck_build.png"), dpi=200)


if __name__ == "__main__":
    main()
