<p align="center"><img src="docs/dashlight-icon.svg" width="96" alt="Dashlight logo"></p>

# Dashlight

Understand your car's warning lights. Read and explain a car's OBD-II diagnostics from an ELM327 adapter: a local web
app, a CLI, and an MCP server (so an assistant such as Claude Code can run diagnostics).
Works with any OBD-II car (petrol or diesel, 2001+ in the EU, 1996+ in the US) and
any ELM327 adapter: USB, Bluetooth or Wi-Fi.

- **Codes**: stored, pending and permanent, per ECU, plus the check-engine light.
- **Explanations** for 9,533 generic codes, with likely causes, symptoms and repair
  difficulty/cost, in English and German (works offline).
- **Live data**, **freeze frame**, **readiness monitors**, **VIN**.
- **Clearing codes** is guarded: it asks for confirmation, and is off by default in the MCP server.
- **Repair check**: every clear is logged, and Dashlight then watches whether the codes come back
  ("P010C came back after 1.2 km") or the repair holds (2 drives / 10 min engine time, or 50 km).
  Clears done with other tools are detected from the scan history.
- **Auto-record**: while `dashlight web` runs, each drive is recorded and scanned automatically when the
  engine starts and stops. Short idle runs are discarded. Can be turned off in Settings.
- **Used-car check**: one guided check for buyers: recently cleared codes, permanent codes, incomplete
  readiness monitors, VIN versus the papers. Gives a plain verdict, questions for the seller, and a PDF.

> Dashlight was called `obd-diag` before. The old commands `obd-diag` and
> `obd-diag-mcp` still work.

## Web app

```bash
uv sync
uv run dashlight web            # opens http://127.0.0.1:8765
```

Everything runs on your computer; no account, no cloud. Pages:

- **Dashboard**: check-engine light, code counts, readiness, battery voltage, live gauges.
- **Live data**: pick any sensor the car supports; gauges, rolling charts or a table;
  record a drive and export it as CSV.
- **Trouble codes**: every control unit's stored, pending and permanent codes, each
  explained (causes ranked by likelihood, symptoms, repair difficulty/cost); freeze
  frame; clear codes (type `CLEAR` to confirm).
- **Readiness**: emission self-tests, in plain language.
- **Code library**: search all 9,533 codes offline.
- **History**: past scans (with a code timeline) and recorded drives.
- **PDF report** (button on Trouble codes and on each past scan): codes explained, next steps,
  the vehicle's scan history (spots cleared codes), readiness before/after, freeze frame and an
  optional recorded drive with charts. English or German; VIN masked unless you choose otherwise.
- **Settings**: adapter port with presets, language (en/de), metric/imperial units,
  theme, VIN masking (on by default, for screenshots).

Options: `--host`, `--web-port`, `--no-browser`. History and settings are kept in
`$XDG_DATA_HOME/dashlight` (usually `~/.local/share/dashlight`). Data from the old
name (`~/.local/share/obd-diag`) is moved there automatically on first start.

### Developing the UI

The UI (`web/`) is Next.js, exported as static files that the Python server serves.

```bash
uv run dashlight web --no-browser   # API on :8765
cd web && npm install && npm run dev   # UI with hot reload on :3000 (talks to :8765)
npm run export   # build and copy into dashlight/web/static (needed before packaging)
```

The built UI (`dashlight/web/static`) is not committed; run `npm run export` before
`uv build` so the wheel includes it.

## CLI quick start

```bash
uv sync
uv run dashlight scan              # full report
uv run dashlight codes --all       # trouble codes
uv run dashlight explain P2463     # offline lookup (add --lang de for German)
uv run dashlight live RPM COOLANT_TEMP MAF --watch 1
uv run dashlight --help
```

Global options: `--port` (default `$OBD_PORT` or `socket://127.0.0.1:35000`),
`--lang en|de` (`$OBD_LANG`), `--json`.

`--port` takes anything pyserial understands: `socket://192.168.0.10:35000` for a
Wi-Fi adapter, `/dev/rfcomm0` or `/dev/ttyUSB0` for serial/Bluetooth.

## Bluetooth adapter on Linux without sudo

A small bridge script (run as a systemd user service) can bridge `127.0.0.1:35000` to a Bluetooth ELM327 over RFCOMM and works
around clone quirks: a slow start after connecting, dropping the link after ~10 s
of silence (it sends keep-alives), and a bare CR repeating the last command.

## MCP server

```bash
claude mcp add dashlight -e OBD_LANG=en -- uv run --project /path/to/dashlight dashlight-mcp
```

Tools: `scan_vehicle`, `read_codes`, `explain_code`, `live_data`, `list_sensors`,
`freeze_frame`, `readiness`, `read_vin`, `clear_codes`. The server connects when a
tool is called and releases the adapter after 60 s idle (`OBD_IDLE_RELEASE_S`).
`clear_codes` needs `OBD_ALLOW_CLEAR=1` and `confirm=true`.

## How it's built (and what it borrows)

| Part | Source | License |
|---|---|---|
| ELM327 init, protocol detection, ISO-TP reassembly, sensor decoders | [python-OBD](https://github.com/brendan-w/python-OBD) (dependency) | GPL-2.0 |
| Code descriptions, causes, symptoms, repair data | [OBDex](https://github.com/foerbsnavi/obdex) (bundled, pinned commit) | CC0 1.0 |
| Per-ECU code parsing, mode 0A, VIN decode, readiness/freeze summaries, CLI, MCP, web app | this project | GPL-2.0-or-later |
| Web UI | Next.js, Tailwind, shadcn/ui, Recharts, lucide | MIT / ISC |

Why python-OBD: it uses the ELM327's normal (auto-formatting) mode, which cheap
"v2.1" clones support, unlike raw-frame (`ATCAF0`) approaches. Its VIN decoder truncates
on some cars and its code decoder merges ECUs, so those are decoded here.

Rebuild the code database: `uv run --with pyyaml python tools/build_dtcdb.py`.

## Tests

`uv run pytest`. The decoding tests use real frames captured from a car.
Frontend: `cd web && npm run typecheck && npm run lint`.
