<p align="center">
  <img src="docs/dashlight-icon.svg" width="88" alt="Dashlight logo">
</p>

<h1 align="center">Dashlight</h1>

<p align="center">
  <b>Understand your car's warning lights.</b><br>
  Open-source OBD-II diagnostics for any car and any ELM327 adapter.<br>
  It runs on your own computer, with no account and no cloud.
</p>

<p align="center">
  <a href="https://github.com/granitr/dashlight/actions/workflows/ci.yml"><img src="https://github.com/granitr/dashlight/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/granitr/dashlight/releases"><img src="https://img.shields.io/github/v/release/granitr/dashlight?color=06b6d4" alt="Release"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776ab" alt="Python 3.10+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--2.0--or--later-blue" alt="License: GPL-2.0-or-later"></a>
</p>

<p align="center">
  <img src="docs/screenshots/hero.png" alt="Dashlight dashboard and trouble codes on desktop and phone" width="900">
</p>

Plug a cheap ELM327 adapter into your car. Dashlight reads the trouble codes from every
control unit and explains each one: what it means, the likely causes ranked by likelihood,
and roughly how hard and how expensive the repair is. After a repair, it tells you whether
the fault came back. It works with any OBD-II car: petrol or diesel, from 2001 in the EU
and 1996 in the US.

## Features

- **Trouble codes, explained.** Stored, pending and permanent codes, read from every control
  unit, plus the check-engine light. 9,533 generic codes, each with causes, symptoms, repair
  difficulty and typical cost, in English and German. Works offline.
- **Repair check.** Every clear is logged. Dashlight then watches your next drives and reports
  either *"P0171 came back after 14.3 km"* or *"Repair looks good"*. It also notices clears
  done with another tool.
- **Automatic drive recording.** When the engine starts, a recording and a scan start; when it
  stops, a final scan runs. Short idle runs are discarded.
- **Used-car check.** One guided check for buyers. It flags recently cleared codes, permanent
  codes, incomplete readiness monitors and a VIN that doesn't match the papers, and gives a
  plain verdict and questions for the seller.
- **Live data.** Every sensor the car supports, as gauges, charts or a table. Record a drive
  and export it as CSV.
- **PDF reports** for a workshop or a buyer: codes explained, next steps, scan history,
  readiness before and after, freeze frame and charts of a recorded drive.
- **Readiness monitors, freeze frame, VIN decoding,** and a searchable code library.
- **Private by default.** All data stays on your computer, and the VIN is masked on screen
  and in reports unless you choose otherwise.
- **CLI and MCP server.** Script it from the terminal, or let an assistant such as
  Claude Code run diagnostics for you.

## Screenshots

| Trouble codes, explained | Used-car check |
|---|---|
| <img src="docs/screenshots/codes.png" alt="Trouble codes with explanations"> | <img src="docs/screenshots/used-car.png" alt="Used-car check verdict"> |
| **Live data** | **Recorded drive** |
| <img src="docs/screenshots/live.png" alt="Live gauges"> | <img src="docs/screenshots/drive.png" alt="Recorded drive charts"> |
| **Code library** | **Light theme** |
| <img src="docs/screenshots/library.png" alt="Offline code library"> | <img src="docs/screenshots/dashboard-light.png" alt="Dashboard in light theme"> |

<sub>Screenshots use made-up demo data.</sub>

## Quick start

You need Python 3.10 or newer and [uv](https://docs.astral.sh/uv/) (or pipx).

```bash
# install the latest release (includes the web UI)
uv tool install "dashlight @ https://github.com/granitr/dashlight/releases/download/v0.2.0/dashlight-0.2.0-py3-none-any.whl"

dashlight web          # opens http://127.0.0.1:8765
```

Then open **Settings** and choose how your adapter is connected:

| Adapter | Port |
|---|---|
| Wi-Fi | `socket://192.168.0.10:35000` (the address in the adapter's manual) |
| USB | `/dev/ttyUSB0` (Linux), `/dev/cu.usbserial-…` (macOS), `COM3` (Windows) |
| Bluetooth | the serial port the OS creates after pairing, e.g. `/dev/rfcomm0` or `COM5` |

### Choosing an adapter

Most connection problems come from the adapter, not from the car. Any ELM327-compatible adapter
that shows up as a serial port (USB, classic Bluetooth) or a network address (Wi-Fi) works.

| Adapter | Connection | Notes |
|---|---|---|
| [OBDLink EX](https://www.obdlink.com/products/obdlink-ex/) | USB | Reliable and fast. The best choice for a laptop. |
| [OBDLink SX](https://www.obdlink.com/products/obdlink-sx/) | USB | Like the EX, older model. |
| [OBDLink LX](https://www.obdlink.com/products/obdlink-lx/) | Bluetooth | Reliable wireless choice for Windows, Linux and Android. |
| [OBDLink MX+](https://www.obdlink.com/products/obdlink-mxp/) | Bluetooth | Like the LX, plus more vehicle networks. |
| [Vgate vLinker FS](https://www.vgatemall.com/) | USB | Good value wired adapter. |
| Cheap "ELM327 v1.5 / v2.1" clones | USB, Bluetooth, Wi-Fi | Often work for reading codes, but quality varies a lot. Some drop the connection or report unsupported commands. |

**Avoid Bluetooth LE-only adapters**, often sold as "for iPhone" (for example the OBDLink CX).
They don't create a serial port, so Dashlight can't use them.

<sub>Dashlight isn't affiliated with these manufacturers. If an adapter works well (or badly) for
you, please [open an issue](https://github.com/granitr/dashlight/issues) so this list stays useful.</sub>

Turn the ignition on and click **Connect**. If the connection drops while the engine
cranks, Dashlight reconnects by itself.

<details>
<summary>Bluetooth on Linux</summary>

Pair the adapter (PIN is usually `1234` or `0000`), then bind it to a serial port:

```bash
sudo rfcomm bind 0 AA:BB:CC:DD:EE:FF   # the adapter's address from `bluetoothctl devices`
```

and use `/dev/rfcomm0` as the port. Some cheap clones drop the link after a few seconds of
silence. Dashlight keeps polling while a page is open and reconnects if the link drops.
</details>

## Command line

```bash
dashlight scan                      # full report: vehicle, check-engine light, codes explained, readiness
dashlight codes --all               # stored, pending and permanent codes
dashlight explain P0171 --lang de   # offline lookup, no car needed
dashlight live RPM COOLANT_TEMP --watch 1
dashlight clear                     # clears codes after asking for confirmation
dashlight --help
```

Global options: `--port` (default `$OBD_PORT` or `socket://127.0.0.1:35000`), `--lang en|de`
(`$OBD_LANG`) and `--json`. `dashlight web` also takes `--host`, `--web-port` and `--no-browser`.

## Use with Claude Code (MCP)

```bash
claude mcp add dashlight -e OBD_PORT=socket://192.168.0.10:35000 -- dashlight-mcp
```

Tools: `scan_vehicle`, `read_codes`, `explain_code`, `live_data`, `list_sensors`,
`freeze_frame`, `readiness`, `read_vin` and `clear_codes`. The server connects when a tool is
called and releases the adapter after 60 s idle (`OBD_IDLE_RELEASE_S`). Clearing codes is off
unless you set `OBD_ALLOW_CLEAR=1`, and even then it needs explicit confirmation.

## How it works

```
 car ── OBD-II port ── ELM327 adapter ── USB / Bluetooth / Wi-Fi ── dashlight (Python)
                                                                    ├─ web app  (FastAPI + Next.js, 127.0.0.1)
                                                                    ├─ CLI
                                                                    └─ MCP server
```

- **Adapter layer:** [python-OBD](https://github.com/brendan-w/python-OBD) handles ELM327 setup,
  protocol detection and sensor decoding. It uses the adapter's normal mode, which cheap "v2.1"
  clones support. Codes are decoded per control unit and VINs are decoded here, because
  python-OBD merges ECUs and truncates some VINs.
- **Code knowledge:** the [OBDex](https://github.com/foerbsnavi/obdex) database (CC0), bundled
  at a pinned commit.
- **Storage:** settings and history (scans, recordings, clear events) stay in
  `~/.local/share/dashlight` (`$XDG_DATA_HOME`).
- **Web UI:** Next.js, Tailwind CSS, shadcn/ui and Recharts, exported as static files and served
  by the Python server. The server binds to `127.0.0.1` by default.

Dashlight reads only the standard OBD-II data that every car since 2001/1996 must provide. It
does not cover manufacturer-specific systems (ABS, airbags, comfort electronics) or coding,
and it doesn't replace a workshop diagnosis.

## Development

```bash
git clone https://github.com/granitr/dashlight && cd dashlight
uv sync
cd web && npm ci && npm run export && cd ..   # build the UI once (Node.js 20.9+)
uv run dashlight web
```

Run the tests with `uv run pytest` (Python) and `cd web && npm run typecheck && npm run lint` (UI).
No car at hand? `uvx peykan elm327 emulate --port 35100` emulates an adapter.
See [CONTRIBUTING.md](CONTRIBUTING.md) for the dev server, conventions and releases.

Dashlight was called `obd-diag` before. The old commands still work, and data in
`~/.local/share/obd-diag` moves over automatically on first start.

## Credits and license

| Part | Source | License |
|---|---|---|
| ELM327 communication, sensor decoders | [python-OBD](https://github.com/brendan-w/python-OBD) | GPL-2.0 |
| Code descriptions, causes, symptoms, repair data | [OBDex](https://github.com/foerbsnavi/obdex) | CC0 1.0 |
| Web UI libraries | Next.js, Tailwind CSS, shadcn/ui, Recharts, lucide | MIT / ISC |

Dashlight is licensed under the [GNU GPL v2.0 or later](LICENSE), as required by python-OBD.

> **Disclaimer:** code explanations are generic. Manufacturer-specific meanings can differ,
> and repair costs are rough guides. Clear codes only after the cause is fixed.
