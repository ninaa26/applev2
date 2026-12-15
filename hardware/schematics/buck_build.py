"""Wiring schematic: ESP32 trap, 2x18650 + buck, with solar charging and the 900 MHz radio.

    /usr/bin/python3 hardware/schematics/buck_build.py

Writes buck_build.svg and buck_build.png next to this file. Part choices are in README.md.
"""

from pathlib import Path

import schemdraw
import schemdraw.elements as elm

OUT = Path(__file__).parent


def wire(d, *pts):
    """Straight segments through the given points."""
    for a, b in zip(pts, pts[1:]):
        if tuple(a) != tuple(b):
            d += elm.Line().at(a).to(b)


def ortho(d, p1, p2, xmid):
    wire(d, p1, (xmid, p1[1]), (xmid, p2[1]), p2)


def pin(name, anchor, side, slot=None):
    if slot:
        return elm.IcPin(name=name, anchorname=anchor, side=side, slot=slot)
    return elm.IcPin(name=name, anchorname=anchor, side=side)


def part(pins, w, h, label, loc="top"):
    ic = elm.Ic(pins=pins, w=w, h=h, label=label, lblloc=loc, lblofst=0.2, lblsize=10).right()
    for side in "LRTB":
        ic.side(side, label_size=8)
    return ic


def main():
    d = schemdraw.Drawing(show=False)
    d.config(fontsize=10, unit=2)

    # solar panel, D1, U1 charger
    u1 = part(
        [
            pin("VIN+", "vp", "left", "2/2"),
            pin("VIN-", "vn", "left", "1/2"),
            pin("BAT+", "bp", "right", "2/2"),
            pin("BAT-", "bn", "right", "1/2"),
            pin("TEMP", "temp", "bottom", "1/2"),
            pin("GND", "gnd", "bottom", "2/2"),
        ],
        w=3.2,
        h=2.4,
        label="U1  CN3722 MPPT\n(set 8.4V)",
    )
    d += u1.at((6.0, 0)).anchor("center")

    pv = elm.Solar().down(3.0).at((0, 1.5))
    d += pv
    d += elm.Label().at((-0.8, 0)).label("PV1\n12V 2-3W", halign="right")
    d += elm.Line().at(pv.start).to((0, u1.vp[1] + 1.2))
    d1 = elm.Schottky().right(2.2).at((0, u1.vp[1] + 1.2)).label("D1 SS34", fontsize=9, loc="top")
    d += d1
    ortho(d, d1.end, u1.vp, d1.end[0] + 0.6)
    ortho(d, pv.end, u1.vn, 2.9)

    th1 = elm.Thermistor().down(1.6).at(u1.temp)
    d += th1
    wire(d, th1.end, (u1.gnd[0], th1.end[1]), u1.gnd)
    d += elm.Label().at((u1.temp[0] - 0.4, th1.center[1])).label("TH1\n10k NTC\n(on cells)", fontsize=9, halign="right")

    # U2 BMS + BT1/BT2
    u2 = part(
        [
            pin("P+", "cp", "left", "2/2"),
            pin("P-", "cn", "left", "1/2"),
            pin("P+", "lp", "right", "2/2"),
            pin("P-", "ln", "right", "1/2"),
            pin("B-", "bm_", "bottom", "1/3"),
            pin("BM", "bmid", "bottom", "2/3"),
            pin("B+", "bpl", "bottom", "3/3"),
        ],
        w=2.8,
        h=2.4,
        label="U2  2S BMS",
    )
    d += u2.at((12.4, 0)).anchor("center")
    d += elm.Line().at(u1.bp).to(u2.cp)
    d += elm.Line().at(u1.bn).to(u2.cn)

    xs = 16.2
    ytop, ymid, ybot = -3.0, -5.2, -7.4
    d += elm.BatteryCell().down().at((xs, ytop)).to((xs, ymid)).label("BT1", loc="bottom", fontsize=9)
    d += elm.BatteryCell().down().at((xs, ymid)).to((xs, ybot)).label("BT2", loc="bottom", fontsize=9)
    d += (
        elm.Label()
        .at((xs + 1.3, (ytop + ybot) / 2))
        .label("18650 x2 in series\n(Samsung 35E)\n7.2V nom", halign="left")
    )
    wire(d, u2.bpl, (u2.bpl[0], -2.0), (xs, -2.0), (xs, ytop))
    wire(d, u2.bmid, (u2.bmid[0], ymid), (xs, ymid))
    d += elm.Dot().at((xs, ymid))
    wire(d, u2.bm_, (u2.bm_[0], ybot - 0.6), (xs, ybot - 0.6), (xs, ybot))

    # F1, SW1, U3 buck
    u3 = part(
        [
            pin("IN+", "ip", "left", "2/2"),
            pin("IN-", "in_", "left", "1/2"),
            pin("OUT+", "op", "right", "2/2"),
            pin("OUT-", "on", "right", "1/2"),
        ],
        w=2.8,
        h=2.4,
        label="U3  LM2596 buck\n(HW-155, 5.0V)",
    )
    d += u3.at((22.6, 0)).anchor("center")
    d += elm.Line().at(u2.lp).right(0.4)
    d += elm.Fuse().right(1.8).label("F1 2A", fontsize=9, loc="top")
    d += elm.Switch().right(1.8).label("SW1", fontsize=9, loc="top")
    d += elm.Line().to(u3.ip)
    d += elm.Line().at(u2.ln).to(u3.in_)
    d += elm.Line().at(u3.on).right(0.5)
    d += elm.Ground()

    # U4 ESP32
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
    pins4 = [
        pin("5V", "e5v", "left", "3/3"),
        pin("GND", "egnd", "left", "2/3"),
        pin("IO0", "eio0", "left", "1/3"),
        pin("CAM", "ecam", "right", "2/2"),
        pin("IO2", "eio2", "right", "1/2"),
    ]
    pins4 += [pin(nm, an, "bottom", f"{i + 1}/{n}") for i, (nm, an) in enumerate(bottom)]
    u4 = part(pins4, w=16.0, h=3.6, label="U4  ESP32-S3 WROOM CAM\n(Freenove)", loc="center")
    d += u4.at((35.6, 0.4)).anchor("center")

    xa = u3.op[0] + 1.2
    d += elm.Line().at(u3.op).to((xa, u3.op[1]))
    d += elm.Dot().at((xa, u3.op[1]))
    ortho(d, (xa, u3.op[1]), u4.e5v, xa)
    d += elm.Label().at((xa + 0.3, u4.e5v[1] + 0.35)).label("+5V", fontsize=9, halign="left")
    d += elm.Line().at(u4.egnd).left(0.6)
    d += elm.Ground()
    d += elm.Line().at(u4.eio0).left(1.5)
    sw2 = elm.Button().down(1.3)
    d += sw2
    d += elm.Ground()
    d += elm.Label().at((sw2.center[0] - 0.5, sw2.center[1])).label("SW2\nBOOT", fontsize=9, halign="right")

    # U5 radio
    rnames = ["3V3", "GND", "SCK", "MOSI", "MISO", "NSS", "BUSY", "DIO1", "RST"]
    u5 = part(
        [pin(nm, f"r{i}", "top", f"{i + 1}/{n}") for i, nm in enumerate(rnames)] + [pin("ANT", "rant", "right")],
        w=16.0,
        h=2.0,
        label="U5  SX1262 915MHz (Core1262-HF / E22-900M22S)",
        loc="bottom",
    )
    d += u5.at((35.6, -6.6)).anchor("center")
    for i, (_, an) in enumerate(bottom):
        d += elm.Line().at(getattr(u4, an)).to(getattr(u5, f"r{i}"))
    yc = (u4.e3v3[1] + u5.r0[1]) / 2 + 0.3
    d += elm.Dot().at((u4.e3v3[0], yc))
    d += elm.Line().at((u4.e3v3[0], yc)).left(1.2)
    d += elm.Capacitor(polar=True).down(1.4).label("C1\n100uF", loc="bottom", fontsize=9)
    d += elm.Ground()
    d += elm.Line().at(u5.rant).right(1.0)
    d += elm.Antenna().label("ANT1\n915MHz\nwhip", loc="right", fontsize=9)

    # J1 camera, LED strips
    j1 = part([pin("FPC", "fpc", "left")], w=3.4, h=1.4, label="J1  OV5640 cam")
    d += j1.at((48.6, 4.4)).anchor("center")
    ortho(d, u4.ecam, j1.fpc, u4.ecam[0] + 2.6)

    def strip(x, ref):
        s = part(
            [pin("DIN", "din", "left"), pin("5V", "v", "bottom", "1/2"), pin("GND", "g", "bottom", "2/2")],
            w=3.4,
            h=1.6,
            label=f"{ref}  WS2812B x16",
        )
        d.add(s.at((x, -2.6)).anchor("center"))
        return s

    s1 = strip(47.0, "LED1")
    s2 = strip(52.6, "LED2")
    xd = u4.eio2[0] + 1.6
    wire(d, u4.eio2, (xd, u4.eio2[1]), (xd, s1.din[1]), s1.din)
    ybr = -0.6
    d += elm.Dot().at((xd, ybr))
    xg2 = s2.din[0] - 0.6
    wire(d, (xd, ybr), (xg2, ybr), (xg2, s2.din[1]), s2.din)
    for s in (s1, s2):
        d += elm.Line().at(s.g).down(0.4)
        d += elm.Ground()
    ybus = -11.0
    wire(d, (xa, u3.op[1]), (xa, ybus), (s2.v[0], ybus))
    for s in (s1, s2):
        d += elm.Line().at((s.v[0], ybus)).to(s.v)
    d += elm.Dot().at((s1.v[0], ybus))

    # notes + title block
    d += (
        elm.Label()
        .at((0, -10.0))
        .label(
            "NOTES:\n"
            "1. Set U1 output to 8.4V with no cells before connecting BT1/BT2.\n"
            "2. TH1 taped between cells, stops charging below 0C.\n"
            "3. LED 5V comes straight off U3, not through U4.\n"
            "4. U5 pins match node_config.example.h (HUB_LINK_RADIO).\n"
            "5. Solar side and radio not built yet.",
            halign="left",
            valign="top",
            fontsize=9,
        )
    )
    tx, ty, tw, th = 41.0, -12.6, 14.0, 3.0
    wire(d, (tx, ty), (tx + tw, ty), (tx + tw, ty - th), (tx, ty - th), (tx, ty))
    wire(d, (tx, ty - 1.4), (tx + tw, ty - 1.4))
    wire(d, (tx + 7.0, ty - 1.4), (tx + 7.0, ty - th))
    d += (
        elm.Label()
        .at((tx + 0.3, ty - 0.7))
        .label("Orchard Sentinel - trap power (18650 + buck), solar, 915MHz radio", halign="left", fontsize=10)
    )
    d += elm.Label().at((tx + 0.3, ty - 2.2)).label("Rev A   12/14/2026", halign="left", fontsize=9)
    d += elm.Label().at((tx + 7.3, ty - 2.2)).label("Sheet 1 of 1", halign="left", fontsize=9)

    d.save(str(OUT / "buck_build.svg"))
    d.save(str(OUT / "buck_build.png"), dpi=200)


if __name__ == "__main__":
    main()
