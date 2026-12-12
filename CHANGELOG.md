# Changelog

## kiln-macro-pack 1.5.0 (Kiln OS plugin)

Ready for Kiln OS 1.3 (plugin API 1.22). On the AD5X nothing else changes: apart from Install more
leaving out plugins made for other printers (below), every macro sends the same lines and gives the
same messages, and Fluidd and Mainsail get the same groups and buttons (`tests/test_golden.py`
checks this against 1.4.0). Still needs plugin API 1.12 (Kiln OS v1.0.1).

- The macros no longer assume one extruder and a heated bed. Without a bed, `KILN_PREHEAT` heats only
  the nozzle (`BED=` other than 0 is an error), `KILN_PID_TUNE` tunes the extruder (`HEATERS=bed` or
  `both` is an error), and `KILN_BED_SOAK_CALIBRATE` says the printer has no heated bed. With more
  than one extruder, `KILN_PREHEAT`, `KILN_PURGE`, `KILN_IFS_LOAD` and `KILN_IFS_SLOT` use the active
  extruder, and `KILN_COOLDOWN` waits until all of them are under 50 C.
- `KILN_PLUGINS` reads `printer.kiln_plugins` (plugin API 1.20) and falls back to
  `printer.ad5x_plugins` on older Kiln OS. On the AD5X both are the same.
- `KILN_PLUGINS` follows plugin API 1.22's printer rules on printers other than the AD5X:
  - A plugin's page says whether the plugin is made for this printer, needs extra hardware, or is
    for other printers, and why it doesn't run there.
  - The main page marks those plugins **blocked** or **confirm**.
  - A plugin that needs its owner's confirmation asks with Kiln's warning. Its **Enable anyway**
    sends `ENABLE_PLUGIN FORCE=1`. A plugin that is already on but is skipped has
    **Run on this printer** instead.
  - A plugin that lacks hardware has no Enable.
  - Install more offers only the plugins that fit this printer. A plugin that doesn't say which
    printers it is for asks first, then installs with `FORCE=1`.
  - None of this shows on the AD5X, except the next point.
- On every printer, the AD5X too, `KILN_PLUGINS` Install more no longer offers a plugin from the
  plugin list whose `devices` names neither `*` nor this printer (one of its compatible names, as
  Kiln OS matches them), for example a plugin made only for the Creator 5 on an AD5X. The page
  counts them as for other printers, and `ACTION=install` refuses them. Plugins without a `devices`
  list are offered as before, and plugins already installed are never hidden.
- `ui-groups.json`: macros list what they need from the printer (`needs`: kiln_os feature names
  such as `ifs` and `soak`, or device features such as `light.chamber` and `camera`). The
  Moonraker part asks Kiln OS what the printer has (`/machine/kiln_os/info`) and adds only the
  buttons whose needs are met. Buttons it leaves out are added at a later start once the printer has
  what they need. Without that information (older Kiln OS) it adds every button, as before.
  `KILN_MACRO_PACK_UI` lists the buttons it left out.

## kiln-macro-pack 1.4.0 (Kiln OS plugin)

- A new **Test features** group in Fluidd and Mainsail with Kiln OS's kiln-host macros: `KILN_HOST`
  (**Klipper host**: which host runs, Python klippy or kiln-host, and why), `KILN_HOST_ON`
  (**kiln-host on (test)**) and `KILN_HOST_OFF` (**kiln-host off**). The macros are Kiln OS's;
  the pack only groups them. `KILN_HOST_ON` and `KILN_HOST_OFF` are off while printing in the
  panels (Kiln OS refuses them then too). `KILN_HOST_ON` and `KILN_HOST_OFF` came with Kiln OS
  v1.2.0 (plugin API 1.13), `KILN_HOST` with v1.3.0-rc2 (marked plugin API 1.21); on an older
  Kiln OS Fluidd and Mainsail leave out the ones it doesn't have. Printers that already have the
  pack get the group once after the update, as with earlier new groups.

## kiln-macro-pack 1.3.2 (Kiln OS plugin)

- `KILN_PURGE`: the nozzle goes back into the purge box after the wipe and stays there, hot, so what
  oozes falls into the box instead of onto the back of the bed (reported by a user). Kiln's wipe
  ends in front of the box; the move back is along Y only. `KILN_PARK` leaves the box first, as
  before.
- `KILN_IFS_FIND_SLOT SLOT=n` now also unloads the slot, as its button says ("then unload it").
  Before, with `SLOT=` it only recorded which slot was in the toolhead and left the filament in.
  With a strand left in the tube above the toolhead sensor it pulls that back, as before.

## kiln-macro-pack 1.3.1 (Kiln OS plugin)

- `KILN_PLUGINS`: long text is cut at the last word that fits, followed by `...`, instead of in the
  middle of a word with no sign that something is missing ("...needs a USB NFC rea" now reads
  "...needs a USB NFC..."). Text that fits is unchanged.
- `KILN_PLUGINS`: buttons fit Fluidd's dialog. The Install page's buttons say only **Install**
  (the line above already names the plugin). A main-page button is at most 36 characters. It always
  shows the version and on or off, then as many marks as fit, in this order: missing, update, needs
  newer OS (shortened from "needs newer Kiln OS"), root, community. The plugin's page and the
  button's colour still show all of them. If the title is still too long, its part in brackets is
  dropped first, then it is cut at a word with `...`: "Kiln Fire (slice from your phone) 0.6.1 -
  on, root" is now "Kiln Fire 0.6.1 - on, root".

## kiln-macro-pack 1.3.0 (Kiln OS plugin)

- `KILN_PLUGINS`: a plugins menu in a Fluidd or Mainsail dialog, like zMod's, instead of reading
  `LIST_PLUGINS` in the console (asked for on Discord). The main page has a button per installed
  plugin with its version, on or off, and markers for an update, a newer Kiln OS needed, root scripts
  and community plugins, plus **Install more**, **Check for updates** (`UPDATE_PLUGIN_CATALOG`) and
  **Close**. A plugin's page shows its description and **Update** (only when there is one),
  **Enable** or **Disable**, **Remove** (plugins installed from the list) and **Back**. **Install
  more** lists the plugin list's plugins that aren't installed and run on this Kiln OS, community
  ones marked with their author. Every change asks first, closes the dialog and runs Kiln OS's own
  command; the answer comes in the console. Changes are refused during a print; viewing works any
  time. The plugin list doesn't say which plugins have root scripts, so an install never accepts
  them (Kiln OS installs such a plugin and leaves it off); its **Enable (needs root)** asks a second
  time and only then sends `ENABLE_PLUGIN ROOT=1`. Text from plugins and the plugin list is cleaned
  for the dialog (`|`, quotes, `;`, `*`, `#`, backslashes, line breaks) and cut short. It is in a new
  **Plugins** group. Update markers and **Check for updates** need Kiln OS 1.2 (plugin API 1.17); on
  an older Kiln OS the menu works without them, so the pack still needs only plugin API 1.12.
- The tests read `plugin.cfg` as Klipper does, cutting each line at its first `#`.

## kiln-macro-pack 1.2.4 (Kiln OS plugin)

- `KILN_REBOOT` and `KILN_SHUTDOWN` restart or switch off the printer from Fluidd's and Mainsail's
  macro panels or the console, so you needn't go to the touch screen (asked for on Discord). They are
  in the Maintenance group as **Restart printer** and **Switch printer off**. Both refuse while a print
  is running or paused, and ask first (`CONFIRM=1` from the console skips the dialog). They call
  Moonraker's `reboot_machine` and `shutdown_machine`, the same path as Fluidd's power menu, so Kiln
  OS's own checks still apply: if it refuses (start-up not finished, the recovery OS being written),
  nothing happens and the reason is in `moonraker.log`.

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
