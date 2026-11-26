#!/usr/bin/env python3
"""The plugin as Kiln OS loads it: plugin.json, plugin.cfg read as Klipper
reads it, and with Kiln OS's tools (KILN_TOOLS=<kiln-os>/tools;
tools/check_plugin.py and test_plugin_repos.sh set it) the plugin manager
enabling and loading it on a stand-in printer, together with the shipped
plugins that are on by default (zmod-compat, nopoop), without a warning.

usage: KILN_TOOLS=~/kiln-os/tools python3 tests/test_plugin.py
"""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kmp  # noqa: E402

NAME = "macro-pack"
fails = 0


def check(name, cond, detail=""):
    global fails
    print("%s %s%s" % ("ok  " if cond else "FAIL", name,
                       "" if cond or not detail else ": %s" % (detail,)))
    fails += not cond


with open(os.path.join(kmp.PLUGIN, "plugin.json")) as f:
    meta = json.load(f)
check("plugin.json name", meta["name"] == NAME)
check("plugin.json requires_os 1.12", meta["requires_os"] == "1.12")
with open(os.path.join(kmp.PLUGIN, "moonraker.conf")) as f:
    mconf = f.read()
check("moonraker.conf loads the component", "[kiln_macro_pack]" in mconf)
check("moonraker.conf update path is the plugin folder",
      "path: /data/ad5x/plugins/%s\n" % NAME in mconf)
check("plugin.cfg parses", len(kmp.CONFIG.sections()) > 20)
check("every macro has gcode", all(
    kmp.CONFIG.has_option(s, "gcode") for s in kmp.CONFIG.sections()))
check("public macros have a description", all(
    kmp.CONFIG.has_option(s, "description") for s in kmp.CONFIG.sections()
    if s.startswith("gcode_macro KILN_")))

tools = os.environ.get("KILN_TOOLS")
if tools:
    sys.path.insert(0, tools)
    import plugin_harness as kiln  # noqa: E402  Kiln OS's stand-in printer
    tmp = tempfile.mkdtemp()
    try:
        sections = {s: dict(kmp.CONFIG.items(s))
                    for s in kmp.CONFIG.sections()}
        rig = kiln.Rig(tmp, sections=sections)
        shutil.copytree(kmp.PLUGIN, os.path.join(rig.user, NAME),
                        ignore=shutil.ignore_patterns("__pycache__", ".git"))
        # Kiln's own plugin from the catalog (its KILN_ names are allowed
        # then), as INSTALL_PLUGIN puts it, and the shipped plugins
        with open(os.path.join(tmp, "catalog.json"), "w") as f:
            json.dump({"plugins": [{
                "name": NAME, "title": "Macro pack",
                "description": meta["description"],
                "url": "https://github.com/djvalic/kiln-macro-pack.git",
                "requires_os": meta["requires_os"],
                "components": ["kiln_macro_pack"]}]}, f)
        shipped = os.path.join(os.path.dirname(os.path.abspath(tools)),
                               "klipper", "plugins")
        for other in ("zmod-compat", "nopoop"):
            shutil.copytree(os.path.join(shipped, other),
                            os.path.join(rig.shipped, other),
                            ignore=shutil.ignore_patterns("__pycache__"))
        rig.start()
        res = rig.gc("ENABLE_PLUGIN", NAME=NAME, RESTART="0")
        check("ENABLE_PLUGIN", res == "ok" and NAME in rig.enabled(), res)
        rig.start()
        check("loaded, not skipped",
              NAME in rig.mod.active and not rig.mod.warnings,
              rig.mod.warnings)
        # Together with the default plugins
        for other in ("zmod-compat", "nopoop"):
            res = rig.gc("ENABLE_PLUGIN", NAME=other, RESTART="0")
            check("ENABLE_PLUGIN %s too" % other, res == "ok", res)
        rig.start()
        check("with zmod-compat and nopoop: no warning",
              NAME in rig.mod.active and not rig.mod.warnings,
              rig.mod.warnings)
    finally:
        shutil.rmtree(tmp)
else:
    print("skip Kiln's plugin manager (KILN_TOOLS not set)")

print("%d failed" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
