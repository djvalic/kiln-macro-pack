# Changelog

## kiln-macro-pack 1.2.3 (Kiln OS plugin)

- The **Z before print** entry (`KILN_Z_MODE`) says it comes with Kiln OS plugin API 1.14
  (`"plugin_api": "1.14"` in `ui-groups.json`). The name check now skips it on an older Kiln OS
  instead of failing there; Fluidd and Mainsail already left it out on such a printer. Nothing
  changes on the printer.

## kiln-macro-pack 1.2.2 (Kiln OS plugin)

- `KILN_Z_MODE` (Kiln OS 1.2: what the printer does about Z before each print, `MODE=mesh|auto|stock`)
  is in the Calibration group as **Z before print**. On an older Kiln OS the macro doesn't exist and
  the entry is simply not shown.

## kiln-macro-pack 1.2.1 (Kiln OS plugin)

- `plugin.json` now says which Klipper hosts the plugin runs on: `"hosts": ["klippy", "kiln-host"]`
  (Kiln OS plugin API 1.13). It was checked on both. Kiln OS 1.12 and older ignore the line, so
  installs there work as before.
