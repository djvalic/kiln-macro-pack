#!/usr/bin/env python3
"""The wiki's macro sections (tools/gen_wiki.py): every grouped macro gets
one, with the pack's own macros' parameters, example and messages; and the
wiki checkout, when there is one, is current (its generated parts match
plugin.cfg and ui-groups.json).

The wiki is a separate checkout (the plugin's folder is cloned whole onto
the printer, so the wiki pages don't live in it): KILN_MACRO_PACK_WIKI, or
../kiln-macro-pack-wiki next to this repository. Without one only the
first part runs.

usage: python3 tests/test_wiki.py
"""
import importlib.util
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
spec_ = importlib.util.spec_from_file_location(
    "gen_wiki", os.path.join(PLUGIN, "tools", "gen_wiki.py"))
G = importlib.util.module_from_spec(spec_)
spec_.loader.exec_module(G)
fails = 0
PAGES = ["Light-and-Sound", "Heat-and-Cool", "Filament-and-IFS",
         "Move-and-Park", "Calibration", "Maintenance", "Plugins",
         "During-Print",
         "Camera", "Test-Features"]


def check(name, cond, detail=""):
    global fails
    print("%s %s%s" % ("ok  " if cond else "FAIL", name,
                       "" if cond or not detail else ": %s" % (detail,)))
    fails += not cond


spec, cfg, notes = G.load()
check("one wiki page per group page", G.pages(spec) == PAGES, G.pages(spec))
with tempfile.TemporaryDirectory() as tmp:
    G.main([tmp])
    text = {p: open(os.path.join(tmp, p + ".md")).read() for p in PAGES}
for g in spec["groups"]:
    page = text[g["wiki"]]
    check("%s: on %s" % (g["name"], g["wiki"]), "### %s" % g["name"] in page)
    for m in g["macros"]:
        check("%s documented" % m["macro"], "#### `%s`" % m["macro"] in page)
        if cfg.has_section("gcode_macro " + m["macro"]):
            sec = page.split("#### `%s`" % m["macro"], 1)[1].split("#### ", 1)[0]
            check("%s: example" % m["macro"],
                  "Example: `%s`" % m["example"] in sec)
            check("%s: example is the macro" % m["macro"],
                  m["example"].split()[0] == m["macro"])
            gcode = cfg.get("gcode_macro " + m["macro"], "gcode")
            for msg in G.refusals(gcode):
                check("%s: message %r" % (m["macro"], msg[:30]),
                      "`%s`" % msg in sec)
# The generated part is replaced, the hand-written part kept
page = "# Title\n\nMine.\n\n" + G.BEGIN + "\n\nold\n" + G.END + "\n\nAlso mine.\n"
new = G.update(page, "new\n")
check("hand-written text kept", new.startswith("# Title\n\nMine.\n\n")
      and new.endswith("\n\nAlso mine.\n") and "old" not in new)

wiki = os.environ.get("KILN_MACRO_PACK_WIKI") or os.path.join(
    os.path.dirname(PLUGIN), "kiln-macro-pack-wiki")
if os.path.isdir(wiki):
    check("wiki at %s is current" % (wiki,), G.main(["--check", wiki]) == 0)
    for p in ("Home", "Fluidd-and-Mainsail", "Safety", "FAQ", "_Sidebar"):
        check("wiki has %s.md" % p, os.path.isfile(os.path.join(
            wiki, p + ".md")))
    side = open(os.path.join(wiki, "_Sidebar.md")).read()
    for p in PAGES:
        check("sidebar links %s" % p, "(%s)" % p in side)
else:
    print("skip the wiki checkout (none at %s)" % (wiki,))

print("%d failed" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
