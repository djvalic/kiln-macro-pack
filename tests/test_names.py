#!/usr/bin/env python3
"""Names: no macro, delayed_gcode or remote method of the pack is one
Kiln OS (its config, its Klipper modules, its shipped plugins) has too;
every Kiln command the pack calls and every macro ui-groups.json groups
exists there; every KILN_ macro of the pack is in ui-groups.json once.

Needs a Kiln OS checkout: KILN_TOOLS=<kiln-os>/tools (check_plugin.py and
test_plugin_repos.sh set it), or KILN_OS=<kiln-os>. KLIPPY=<klippy dir>
(optional) adds Klipper's own commands.

usage: KILN_OS=~/kiln-os python3 tests/test_names.py
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kmp  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    print("%s %s%s" % ("ok  " if cond else "FAIL", name,
                       "" if cond or not detail else ": %s" % (detail,)))
    fails += not cond


def kiln_dir():
    if os.environ.get("KILN_OS"):
        return os.path.expanduser(os.environ["KILN_OS"])
    if os.environ.get("KILN_TOOLS"):
        return os.path.dirname(os.path.abspath(os.environ["KILN_TOOLS"]))
    return None


def kiln_api(kiln):
    """the checkout's PLUGIN_API_VERSION, or None"""
    try:
        with open(os.path.join(kiln, "klipper/extras/ad5x_plugins.py")) as f:
            m = re.search(r'^PLUGIN_API_VERSION\s*=\s*["\']([0-9.]+)',
                          f.read(), re.M)
    except OSError:
        return None
    return m.group(1) if m else None


def vtuple(v):
    return tuple(int(x) for x in v.split("."))


SECTION = re.compile(r'^\[(gcode_macro|delayed_gcode)\s+([A-Za-z0-9_]+)\]',
                     re.M)
COMMAND = re.compile(r'register_command\(\s*[\'"]([A-Za-z0-9_]+)[\'"]', re.S)
CMD_DEF = re.compile(r'def cmd_([A-Z0-9_]+)\(')
REMOTE = re.compile(r'["\']?(\w+)["\']?\s*$')


def scan(root):
    """(macros and delayed_gcode names, commands, remote methods) of the
    .cfg and .py files under ROOT, upper case"""
    macros, commands, remotes = {}, set(), set()
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in ("__pycache__", ".git")]
        for fn in files:
            path = os.path.join(d, fn)
            if fn.endswith(".cfg"):
                with open(path, errors="replace") as f:
                    for kind, name in SECTION.findall(f.read()):
                        macros.setdefault(name.upper(), set()).add(path)
            elif fn.endswith(".py"):
                with open(path, errors="replace") as f:
                    text = f.read()
                commands.update(n.upper() for n in COMMAND.findall(text))
                commands.update(CMD_DEF.findall(text))
                remotes.update(re.findall(
                    r'(?:REMOTE_\w+\s*=\s*|register_remote_method\(\s*)'
                    r'["\']([a-z0-9_]+)["\']', text))
    return macros, commands, remotes


def main():
    kiln = kiln_dir()
    if not kiln or not os.path.isdir(os.path.join(kiln, "klipper")):
        print("skip: no Kiln OS checkout (KILN_TOOLS or KILN_OS)")
        return 0
    k_macros, k_cmds, k_remotes = scan(os.path.join(kiln, "klipper"))
    m_macros, m_cmds, m_remotes = scan(os.path.join(kiln, "moonraker"))
    k_remotes |= m_remotes
    klippy = os.environ.get("KLIPPY")
    if klippy:
        _, kl_cmds, _ = scan(os.path.expanduser(klippy))
        k_cmds |= kl_cmds
    known = set(k_macros) | k_cmds

    cfg = kmp.CONFIG
    mine = {s.split(None, 1)[1].upper() for s in cfg.sections()
            if s.split(None, 1)[0] in ("gcode_macro", "delayed_gcode")}
    check("the pack has its macros", len(mine) > 20, len(mine))
    for name in sorted(mine):
        clash = sorted(k_macros.get(name, ()))
        if name in k_cmds:
            clash.append("a Klipper module's command")
        check("%s: not Kiln's" % (name,), not clash, clash)
        check("%s: pack's prefix" % (name,),
              name.startswith(("KILN_", "_KILN_MACRO_PACK_")))
    check("remote method kiln_macro_pack_ui: not Kiln's",
          "kiln_macro_pack_ui" not in k_remotes)

    # The Kiln commands and macros the pack sends exist
    used = set()
    for sec in cfg.sections():
        if cfg.has_option(sec, "gcode"):
            for line in cfg.get(sec, "gcode").splitlines():
                line = line.strip()
                if line.startswith("{") or not line:
                    continue
                line = re.sub(r'\{[^{}]*\}', 'X', line)
                m = re.match(r'^([A-Z_][A-Z0-9_]*)\b', line)
                if m:
                    used.add(m.group(1))
    standard = {"G1", "G4", "G28", "G90", "M83", "M104", "M109", "M140",
                "M190", "M400", "RESPOND", "SET_LED", "SAVE_VARIABLE",
                "SET_GCODE_VARIABLE", "UPDATE_DELAYED_GCODE",
                "SAVE_GCODE_STATE", "RESTORE_GCODE_STATE",
                "TURN_OFF_HEATERS"}
    for name in sorted(used - standard - mine):
        check("%s: Kiln OS has it" % (name,), name in known)

    # ui-groups.json: each grouped macro is the pack's or Kiln's, once
    with open(os.path.join(kmp.PLUGIN, "ui-groups.json")) as f:
        spec = json.load(f)
    grouped = [m["macro"] for g in spec["groups"] for m in g["macros"]]
    check("ui-groups.json: no macro twice",
          len(grouped) == len(set(grouped)),
          sorted({m for m in grouped if grouped.count(m) > 1}))
    # An entry with "plugin_api" is a Kiln OS macro that came with that
    # plugin API version; on an older Kiln OS it doesn't exist, and Fluidd
    # and Mainsail don't show a grouped macro the printer doesn't have.
    api = kiln_api(kiln)
    for m in (m for g in spec["groups"] for m in g["macros"]):
        name, since = m["macro"], m.get("plugin_api")
        if since and api and vtuple(api) < vtuple(since):
            check("ui-groups.json %s: not in Kiln OS plugin API %s (comes "
                  "with %s)" % (name, api, since),
                  name not in mine and name not in k_macros)
            continue
        check("ui-groups.json %s: exists" % (name,),
              name in mine or name in k_macros)
    public = {n for n in mine if not n.startswith("_")}
    for name in sorted(public - set(grouped)):
        check("%s: in ui-groups.json" % (name,), False)
    for g in spec["groups"]:
        reuse = g.get("fluidd_category")
        if reuse:
            check("group %s: Kiln's Fluidd category %s exists" % (
                g["id"], reuse), reuse in open(os.path.join(
                    kiln, "buildroot/board/ad5x/rootfs-overlay/usr/share/ad5x/"
                    "fluidd-macros.json")).read())
    return fails


if __name__ == "__main__":
    n = main()
    print("%d failed" % n if n else "all passed")
    sys.exit(1 if n else 0)
