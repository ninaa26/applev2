# Docs

What each page is for. How the team works (branches, checks, deploying) is in
[CONTRIBUTING.md](../CONTRIBUTING.md); model training is in [ml/README.md](../ml/README.md).

## Setting up and running

| Page | For |
|---|---|
| [esp32-traps.md](esp32-traps.md) | ESP32 camera traps and the hub they send through: adding them, firmware, fixing and updating in the field |
| [server-on-linux.md](server-on-linux.md) | The server on the Pi 5 (and later a cloud machine): install, Tailscale, backups and restoring |
| [server-on-mac.md](server-on-mac.md) | The server on the team Mac, and trying everything without a Pi |
| [bring-up.md](bring-up.md) | A Pi with its own camera, from a blank card to photos on the dashboard (the first design, and the bench rig) |
| [wiring.md](wiring.md) | Wiring one trap unit |

## Checking it works

| Page | For |
|---|---|
| [evaluation.md](evaluation.md) | Measuring the pipeline's counts against a person's, with `sentinel-server evaluate` |
| [camera-bench.md](camera-bench.md) | Comparing cameras on the same printed checkerboard |

## Background

These are records, each dated at its top, not instructions to follow.

| Page | For |
|---|---|
| [cv-research-status.md](cv-research-status.md) | What the imaging, detection and counting literature says, and what the repo did about each point (as of Oct 8 2026) |
| [ml-research-status.md](ml-research-status.md) | The same for data, classification and evaluation (as of Oct 8 2026) |
| [cornell-ipm-delta-traps.md](cornell-ipm-delta-traps.md) | How Cornell IPM, NEWA and the NY trap network set up, check, record and act on CM, OFM and OBLR delta traps, checked against the server's models (as of Dec 4 2026) |
| [delta-trap-data-catalog.md](delta-trap-data-catalog.md) | Everything recorded, graphed and analysed from those traps, ranked from what times a spray to what only a camera could add (as of Dec 4 2026) |
| [backend-practices.md](backend-practices.md) | Python backend and GitHub repo practices, each checked against this repo, with what's done |
| [website-plan.md](website-plan.md) | The grower website: what exists, how it is built, and the stages (logins, alerts, map, timing chart) one pull request at a time |
| [code-review/](code-review/) | The review ledger: checked findings from the code reviews, and the raw review output |
