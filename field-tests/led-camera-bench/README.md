# LED + camera bench

Test firmware for the camera board and a page on the Mac: turn each WS2812 strip on and off, set the
brightness, and take photos.

## Wiring

| Strip pad | To |
|---|---|
| 5V (both strips) | 5 V supply (the buck's output +, or the board's 5V pin on USB) |
| GND (both strips) | GND |
| Left strip DIN | 330 Ω → GPIO14 |
| Right strip DIN | 330 Ω → GPIO21 |

## Run it

Plug the board in by its own USB port (it shows up as `/dev/cu.usbmodem…`, "USB-Serial/JTAG"), then:

```bash
cd field-tests/led-camera-bench
pio run -t upload
~/.local/share/uv/tools/platformio/bin/python bench.py   # any Python with pyserial
```

Open http://127.0.0.1:8780/ (or the `led-bench` preview server in `.claude/launch.json`). Photos
(1600×1200 JPEG) are saved in `photos/` (gitignored).

Afterwards flash the trap firmware back (`device/esp32-node`, `pio run -e release -t upload`). This build uses
the same partition table and doesn't touch the camera's stored trap id and key.

## Checked

Dec 9 2026, camera T2's board (MAC e8:f6:0a:a3:a6:38): page, strip commands and photos work (150 kB in
1.4 s). The board reports sensor 0x5640, an OV5640, not the OV3660 the firmware README names.
