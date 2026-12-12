# kiln-macro-pack

A [Kiln OS](https://github.com/djvalic/kiln-os) plugin for Flashforge AD5X
printers: one-click macros for Fluidd and Mainsail, grouped in their macro
panels. Light and light auto, preheat for a material or an IFS slot, cool
down, purge, park, the IFS jobs (load, eject, pre-feed, slot material,
auto-refill, tool map), PID and input shaper tuning, the bed soak, the
nozzle size, the nozzle guard and the power-loss resume, restarting or
switching off the printer, a plugins menu (installed plugins, updates,
install more, switch on or off, remove), and the camera: snapshots (by
hand, after the first layer, when a print ends, with the chamber light if
you like), camera status, and cameras on, off or restarted. A Test
features group lists Kiln OS's own kiln-host switch (`KILN_HOST`,
`KILN_HOST_ON`, `KILN_HOST_OFF`).

The pack adds 33 macros, all named `KILN_...`, and groups them with the
useful macros Kiln OS already has. Each macro checks its numbers, keeps the
nozzle at or below 300 C, refuses to move or heat during a print, and asks
before anything long or that restarts Klipper or the printer.

Needs Kiln OS v1.0.1 or newer (plugin API 1.12). It brings a small
Moonraker component (`moonraker/components/kiln_macro_pack.py`) that adds
the groups to Fluidd's and Mainsail's settings once, without replacing
yours, and does the camera work.

**Documentation: [the wiki](https://github.com/djvalic/kiln-macro-pack/wiki)**,
with one page per group.

## Install

On the touch screen: Settings > Plugins, Macro pack, Install. Or in the
console:

```
INSTALL_PLUGIN NAME=macro-pack ENABLE=1
```

Klipper and Moonraker restart once; reload the Fluidd or Mainsail page.
In Mainsail the groups show in expert mode (Settings > Macros); simple mode
lists the macros in one panel.

## Remove

```
KILN_MACRO_PACK_UI ACTION=remove
PLUGIN_DISABLE NAME=macro-pack
```

The first line takes out the groups the pack added and you haven't
changed; the second switches the pack off (`REMOVE_PLUGIN NAME=macro-pack`
deletes it).

## Files

| File | What |
|---|---|
| `plugin.cfg` | The macros |
| `ui-groups.json` | The groups, button labels, which buttons are off while printing, and what each needs from the printer |
| `moonraker/components/kiln_macro_pack.py` | Adds and removes the groups in Fluidd and Mainsail |
| `moonraker.conf` | Loads the component; updates from Fluidd |
| `tests/` | `python3 tests/test_macros.py` and the others; with `KILN_TOOLS=<kiln-os>/tools` also Kiln's plugin manager and the name check. `tests/test_golden.py` holds the AD5X to what 1.4.0 did (`tests/golden.py`), apart from Install more leaving out plugins made for other printers |
| `tools/gen_wiki.py` | Writes the wiki's macro sections from `plugin.cfg` and `ui-groups.json` |

## Licence

GPLv3, see `LICENSE`.
