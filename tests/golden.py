#!/usr/bin/env python3
"""The golden record of what the pack does on an AD5X: every macro of
plugin.cfg rendered over a fixed set of printer states and parameters
(the lines it sends, its remote calls, or its error), and the groups the
Moonraker part merges into Fluidd's and Mainsail's settings from Kiln
OS's defaults. tests/test_golden.py replays it on the current files and
wants the same answer, so a change for other printers can't change the
AD5X's.

The record (tests/fixtures/golden-1.4.json) was written from release
1.4.0's files; the printer states are kept in it, so it doesn't follow
later edits of the other tests' fixtures. Write it again only when a
change on the AD5X is meant (and say so in CHANGELOG.md).

Not a test itself (no test_ prefix): tests/test_golden.py compares.

usage: python3 tests/golden.py --write   (writes the record)
"""
import copy
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kmp  # noqa: E402
from jinja2.sandbox import SandboxedEnvironment  # noqa: E402

RECORD = os.path.join(HERE, "fixtures", "golden-1.4.json")


# Printer states

def plugins_status(old=False):
    """printer.ad5x_plugins as Kiln OS 1.2 (plugin API 1.17) reports it,
    OLD as 1.0.1 (1.12) does (a frozen copy of test_macros.py's)"""
    def inst(source="user", desc="", version="1.0", author="djvalic",
             requires_os="1.3", compatible=True, root=False,
             community=False, update=False):
        return {"source": source, "description": desc, "version": version,
                "author": author, "url": "", "requires_os": requires_os,
                "compatible": compatible, "owns_ifs": False, "root": root,
                "root_installed": False, "pinned": source == "user",
                "update": update, "commit": "a" * 40 if source == "user"
                else "", "community": community}

    def entry(title, desc, community=False, author="", requires_os="1.3",
              compatible=True, installed=False):
        return {"title": title, "description": desc, "url": "https://x",
                "requires_os": requires_os, "author": author,
                "commit": "b" * 40, "community": community,
                "compatible": compatible, "installed": installed}

    st = {
        "api_version": "1.17",
        "enabled": ["notify", "zmod-compat", "gone", "macro-pack"],
        "available": {
            "notify": inst(desc='Alerts | Telegram; "fast" #1 *new*\\\nnext',
                           version="1.4.2", update=True),
            "power-relay": inst(desc="A relay", version="0.2.0",
                                author="someone", root=True,
                                community=True, requires_os="1.16"),
            "future": inst(desc="Too new", version="2.0", compatible=False,
                           requires_os="1.99", community=True),
            "zmod-compat": inst(source="shipped", desc="zMod's macros",
                                version="1.4.0", requires_os=""),
            "macro-pack": inst(desc="Everyday macros", version="1.4.0"),
            "spare": inst(desc="Off, mine, no root", version="0.1.0"),
            "long-name-plugin": inst(
                desc="word " * 60, version="10.20.30-beta.4",
                root=True, community=True, update=True),
        },
        "catalog": {
            "notify": entry("Notifications", "x", installed=True),
            "power-relay": entry("Power relay", "x", community=True,
                                 author="someone", installed=True),
            "timelapse": entry("Timelapse", "Videos | from the camera"),
            "webslicer": entry("Kiln Fire (slice from your phone)",
                               "A slicer", community=True,
                               author='A "B"'),
            "edge": entry("Edge", "x", requires_os="1.99",
                          compatible=False),
            "long-name-plugin": entry(
                "A very long plugin title (with a part in brackets)", "x",
                community=True, installed=True),
        },
        "catalog_info": {"source": "image", "os_line": "1.2", "serial": 1,
                         "url": ""},
        "job": {"name": "", "action": "", "state": "idle", "message": ""},
        "warnings": [], "ifs_owner": "", "host": "kiln-host",
        "host_reason": ""}
    if old:
        st["api_version"] = "1.12"
        del st["catalog_info"]
        for i in st["available"].values():
            del i["update"], i["commit"]
    return st


def ad5x():
    """kmp's printer with the objects every AD5X has that the 1.4 tests
    left out (the heated bed, the toolhead's extruder)"""
    p = kmp.base_printer()
    p["heater_bed"] = {"target": 0., "temperature": 25., "power": 0.}
    p["toolhead"]["extruder"] = "extruder"
    p["ad5x_plugins"] = plugins_status()
    return p


def variant(base, **changes):
    p = copy.deepcopy(base)
    for path, value in changes.items():
        keys = path.split("|")
        d = p
        for k in keys[:-1]:
            d = d.setdefault(k, {})
        if value is kmp.DELETE:
            d.pop(keys[-1], None)
        else:
            d[keys[-1]] = value
    return p


def printers():
    b = ad5x()
    out = {
        "idle": b,
        "printing": variant(b, **{"print_stats|state": "printing"}),
        "paused": variant(b, **{"print_stats|state": "paused"}),
        "complete": variant(b, **{"print_stats|state": "complete"}),
        "unhomed": variant(b, **{"toolhead|homed_axes": ""}),
        "low_z_in_box": variant(b, **{"toolhead|position": {
            "x": 52.5, "y": 229., "z": 1.}}),
        "hot": variant(b, **{"extruder": {"target": 235.,
                                          "temperature": 230.}}),
        "cool80": variant(b, **{"extruder": {"target": 0.,
                                             "temperature": 80.}}),
        "cool45": variant(b, **{"extruder": {"target": 0.,
                                             "temperature": 45.}}),
        "low_max": variant(b, **{
            "configfile|settings|extruder|max_temp": 280.,
            "configfile|settings|heater_bed|max_temp": 90.}),
        "no_ifs": variant(b, ifs=kmp.DELETE, ifs_materials=kmp.DELETE),
        "slot0": variant(b, **{"ifs|channel": 0}),
        "slot3": variant(b, **{"ifs|channel": 3}),
        "tube": variant(b, **{"ifs|tube_blocked": True}),
        "no_light": variant(b, **{"led chamber_led": kmp.DELETE}),
        "light_on": variant(b, **{"led chamber_led": {
            "color_data": [[0., 0., 0., 0.5]]}}),
        "auto_on": variant(b, **{"save_variables|variables": {
            "kiln_light_auto": 1, "kiln_light_auto_minutes": 5.}}),
        "auto_on_printing": variant(b, **{
            "save_variables|variables": {"kiln_light_auto": 1,
                                         "kiln_light_auto_minutes": 5.},
            "print_stats|state": "printing"}),
        "auto_on_done": variant(b, **{
            "save_variables|variables": {"kiln_light_auto": 1,
                                         "kiln_light_auto_minutes": 0.},
            "print_stats|state": "complete",
            "gcode_macro _KILN_MACRO_PACK_LIGHT_STATE": {
                "last": "printing", "left": 0}}),
        "auto_counting": variant(b, **{
            "save_variables|variables": {"kiln_light_auto": 1},
            "gcode_macro _KILN_MACRO_PACK_LIGHT_STATE": {
                "last": "complete", "left": 5}}),
        "resume": variant(b, ad5x_resume={"available": True,
                                          "file": "cube.gcode", "z": 4.2,
                                          "time": 1.}),
        "resume_printing": variant(b, **{
            "ad5x_resume": {"available": True, "file": "cube.gcode",
                            "z": 4.2, "time": 1.},
            "print_stats|state": "printing"}),
        "guard": variant(b, ad5x_nozzle_guard={"enabled": True}),
        "no_nozzle_obj": variant(b, ad5x_nozzle=kmp.DELETE),
        "plugins_old": variant(b, ad5x_plugins=plugins_status(old=True)),
        "plugins_busy": variant(b, **{"ad5x_plugins|job": {
            "name": "notify", "action": "update", "state": "running",
            "message": "update notify: fetching | #1"}}),
        "plugins_none": variant(b, ad5x_plugins=kmp.DELETE),
        "plugins_empty": variant(b, ad5x_plugins=dict(
            plugins_status(), available={}, enabled=[])),
    }
    return out


# Calls: per macro, the parameter sets; every set runs on every printer
# state of its list (ALL: the general ones)

GENERAL = ["idle", "printing", "paused", "complete", "unhomed",
           "low_z_in_box", "hot", "cool80", "cool45", "low_max", "no_ifs",
           "slot0", "slot3", "tube", "no_light", "light_on"]
BAD = ["abc", "", "[nozzle_temperature]", "nan", "inf", "-5", "1e9"]


def with_bad(key, good, extra=None):
    out = [{}] + [{key: v} for v in good] + [{key: v} for v in BAD]
    return out + (extra or [])


CALLS = {
    "_KILN_MACRO_PACK_ASK": ([{}, {"TITLE": "T", "TEXT": "x y",
                                   "RUN": "KILN_X CONFIRM=1",
                                   "LABEL": "Go"}], ["idle"]),
    "_KILN_MACRO_PACK_ASK_END": ([{}], ["idle"]),
    "_KILN_MACRO_PACK_LIFT": ([{}, {"Z": "5"}, {"Z": "100", "OUT": "1"},
                               {"Z": "500"}, {"OUT": "1"}],
                              ["idle", "low_z_in_box"]),
    "KILN_LIGHT": (with_bad("S", ["0", "40", "100", "100.5"]),
                   ["idle", "no_light", "light_on", "printing"]),
    "KILN_LIGHT_AUTO": ([{}, {"ENABLE": "1"}, {"ENABLE": "0"},
                         {"ENABLE": "2"}, {"MINUTES": "10"},
                         {"MINUTES": "0"}, {"MINUTES": "121"},
                         {"MINUTES": "x"},
                         {"ENABLE": "1", "MINUTES": "3"}],
                        ["idle", "no_light", "auto_on", "printing"]),
    "_KILN_MACRO_PACK_LIGHT_STATE": ([{}], ["idle"]),
    "_KILN_MACRO_PACK_LIGHT_STEP": ([{}], [
        "idle", "auto_on", "auto_on_printing", "auto_on_done",
        "auto_counting", "no_light"]),
    "KILN_SOUND": ([{}, {"ENABLE": "1"}, {"ENABLE": "x"},
                    {"VOLUME": "60"}, {"VOLUME": "60.5"},
                    {"VOLUME": "101"}, {"TEST": "1"},
                    {"ENABLE": "0", "VOLUME": "0", "TEST": "1"}], ["idle"]),
    "KILN_PREHEAT": ([{}, {"SLOT": "1"}, {"SLOT": "2"}, {"SLOT": "3"},
                      {"SLOT": "4"}, {"SLOT": "5"}, {"SLOT": "x"},
                      {"MATERIAL": "PLA"}, {"MATERIAL": "petg"},
                      {"MATERIAL": "WOOD"}, {"MATERIAL": "ABS",
                                             "WAIT": "1"},
                      {"NOZZLE": "200", "BED": "60"},
                      {"NOZZLE": "200"}, {"BED": "70"},
                      {"NOZZLE": "310", "BED": "60"},
                      {"NOZZLE": "200", "BED": "120"},
                      {"NOZZLE": "abc", "BED": "60"},
                      {"NOZZLE": "200", "BED": "nan"},
                      {"SLOT": "2", "MATERIAL": "PLA"},
                      {"SLOT": "2", "NOZZLE": "230", "BED": "0",
                       "WAIT": "1"}], GENERAL),
    "KILN_COOLDOWN": ([{}, {"CONFIRM": "1"}],
                      ["idle", "printing", "paused"]),
    "_KILN_MACRO_PACK_COOL_STEP": ([{}], ["idle", "hot", "cool80",
                                          "cool45"]),
    "KILN_BED_SOAK": ([{}, {"ENABLE": "1"}, {"ENABLE": "0"},
                       {"ENABLE": "x"}], ["idle", "printing"]),
    "KILN_BED_SOAK_CALIBRATE": (with_bad("BED", ["40", "60", "110", "111",
                                                 "39"],
                                         [{"BED": "70", "CONFIRM": "1"},
                                          {"CONFIRM": "1"}]),
                                ["idle", "printing", "low_max"]),
    "KILN_PURGE": (with_bad("LENGTH", ["1", "30", "150", "151"],
                            [{"TEMP": "240"}, {"TEMP": "160"},
                             {"TEMP": "320"}, {"TEMP": "x"},
                             {"LENGTH": "50", "TEMP": "250"}]), GENERAL),
    "KILN_IFS_LOAD": ([{}, {"SLOT": "1"}, {"SLOT": "4"}, {"SLOT": "0"},
                       {"SLOT": "1.0"}, {"SLOT": "x"},
                       {"SLOT": "2", "TEMP": "240"},
                       {"SLOT": "2", "TEMP": "140"},
                       {"SLOT": "2", "TEMP": "290"},
                       {"SLOT": "2", "TEMP": "x"}],
                      ["idle", "printing", "no_ifs", "low_max"]),
    "KILN_IFS_EJECT": ([{}, {"SLOT": "1"}, {"SLOT": "5"}, {"SLOT": "x"}],
                       ["idle", "printing", "no_ifs"]),
    "KILN_IFS_PREFEED": ([{}, {"SLOT": "3"}, {"SLOT": "5"}],
                         ["idle", "printing", "no_ifs"]),
    "KILN_IFS_SLOT": ([{}, {"SLOT": "1"}, {"SLOT": "1", "TYPE": "pla"},
                       {"SLOT": "1", "TYPE": "PETG-CF"},
                       {"SLOT": "1", "TYPE": "a b"},
                       {"SLOT": "1", "TYPE": ""},
                       {"SLOT": "1", "COLOR": "ff8800"},
                       {"SLOT": "1", "COLOR": "F80"},
                       {"SLOT": "1", "COLOR": "GG0000"},
                       {"SLOT": "1", "TEMP": "220"},
                       {"SLOT": "1", "TEMP": "290"},
                       {"SLOT": "2", "TYPE": "ABS", "COLOR": "000000",
                        "TEMP": "250"},
                       {"SLOT": "9", "TYPE": "PLA"}],
                      ["idle", "printing", "no_ifs", "low_max"]),
    "KILN_IFS_REFILL": ([{}, {"ENABLE": "1"}, {"ENABLE": "3"},
                         {"MATCH": "Similar"}, {"MATCH": "close"},
                         {"ENABLE": "0", "MATCH": "any"}],
                        ["idle", "no_ifs"]),
    "KILN_IFS_TOOL_MAP": ([{}, {"MODE": "fixed"}, {"MODE": "LOADED"},
                           {"MODE": "x"}], ["idle", "no_ifs"]),
    "KILN_IFS_FIND_SLOT": ([{}, {"SLOT": "2"}, {"SLOT": "0"},
                            {"SLOT": "x"}],
                           ["idle", "printing", "no_ifs", "tube"]),
    "KILN_IFS_STOP": ([{}], ["idle", "printing", "no_ifs"]),
    "KILN_PARK": ([{}, {"WHERE": "front"}, {"WHERE": "Center"},
                   {"WHERE": "back"}, {"WHERE": "box"}, {"WHERE": "top"}],
                  ["idle", "printing", "unhomed", "low_z_in_box"]),
    "KILN_PID_TUNE": ([{}, {"HEATERS": "extruder"}, {"HEATERS": "bed"},
                       {"HEATERS": "Both"}, {"HEATERS": "chamber"},
                       {"CONFIRM": "1"}, {"CONFIRM": "1", "HEATERS": "bed"}],
                      ["idle", "printing"]),
    "KILN_SHAPER_TUNE": ([{}, {"CONFIRM": "1"}], ["idle", "printing"]),
    "KILN_NOZZLE_SIZE": ([{}, {"SIZE": "0.6"}, {"SIZE": "0.60"},
                          {"SIZE": "0.5"}, {"SIZE": "x"},
                          {"SIZE": "0.4", "CONFIRM": "1"}],
                         ["idle", "printing", "no_nozzle_obj"]),
    "KILN_REBOOT": ([{}, {"CONFIRM": "1"}], ["idle", "printing"]),
    "KILN_SHUTDOWN": ([{}, {"CONFIRM": "1"}], ["idle", "printing"]),
    "KILN_NOZZLE_GUARD": ([{}, {"ENABLE": "1"}, {"ARM": "0"},
                           {"ENABLE": "2"}, {"THRESHOLD": "300"},
                           {"THRESHOLD": "10"}, {"THRESHOLD": "x"},
                           {"ENABLE": "1", "ARM": "1",
                            "THRESHOLD": "250.7"}], ["idle", "guard"]),
    "KILN_RESUME_INTERRUPTED": ([{}, {"CONFIRM": "1"}],
                                ["idle", "resume", "resume_printing"]),
    "KILN_CLEAR_INTERRUPTED": ([{}, {"CONFIRM": "1"}],
                               ["idle", "resume"]),
    "KILN_CAMERA_STATUS": ([{}], ["idle"]),
    "KILN_CAMERA_SNAPSHOT": ([{}, {"CAMERA": "2", "LIGHT": "1"},
                              {"CAMERA": "3"}, {"CAMERA": "x"},
                              {"LIGHT": "2"}], ["idle", "printing"]),
    "KILN_CAMERA_AUTO": ([{}, {"SNAP": "Both"}, {"LIGHT": "1"},
                          {"SNAP": "always"}, {"LIGHT": "on"},
                          {"SNAP": "off", "LIGHT": "0"}], ["idle"]),
    "KILN_CAMERA_ON": ([{}], ["idle", "printing"]),
    "KILN_CAMERA_OFF": ([{}], ["idle", "printing"]),
    "KILN_CAMERA_RESTART": ([{}], ["idle", "printing"]),
    "KILN_MACRO_PACK_UI": ([{}, {"ACTION": "apply"}, {"ACTION": "Remove"},
                            {"ACTION": "x"}], ["idle"]),
}
PLUGIN_PRINTERS = ["idle", "printing", "plugins_old", "plugins_busy",
                   "plugins_none", "plugins_empty"]
PLUGIN_NAMES = ["notify", "power-relay", "future", "zmod-compat", "gone",
                "macro-pack", "spare", "long-name-plugin", "timelapse",
                "webslicer", "edge", "nothere"]


def plugin_calls():
    out = [{}, {"PAGE": "install"}, {"PAGE": "main"}, {"PAGE": "x"},
           {"ACTION": "catalog"}, {"ACTION": "x"}, {"ACTION": "enable"}]
    for n in PLUGIN_NAMES:
        out.append({"PLUGIN": n})
        for a in ("install", "update", "enable", "disable", "remove"):
            out.append({"ACTION": a, "PLUGIN": n})
            out.append({"ACTION": a, "PLUGIN": n, "CONFIRM": "1"})
        out.append({"ACTION": "enable", "PLUGIN": n, "CONFIRM": "1",
                    "ROOT": "1"})
    return out


CALLS["KILN_PLUGINS"] = (plugin_calls(), PLUGIN_PRINTERS)
DELAYED = {"_KILN_MACRO_PACK_LIGHT_TICK": ([{}], ["idle"]),
           "_KILN_MACRO_PACK_COOL_TICK": ([{}], ["idle"])}


class Renderer:
    """kmp.render with each macro compiled once, and any failure kept as
    the answer (an error is what Klipper would show)"""
    def __init__(self, cfg=None):
        self.cfg = cfg or kmp.CONFIG
        self.env = SandboxedEnvironment("{%", "%}", "{", "}")
        self.cache = {}

    def __call__(self, section, name, params, printer):
        key = (section, name)
        if key not in self.cache:
            self.cache[key] = self.env.from_string(
                self.cfg.get("%s %s" % key, "gcode"))
        remote = []
        ctx = {"params": {k.upper(): str(v) for k, v in params.items()},
               "printer": printer,
               "action_raise_error": kmp.raise_error,
               "action_respond_info": lambda msg: "",
               "action_call_remote_method":
                   lambda method, **kw: remote.append([method, kw]) or ""}
        try:
            out = self.cache[key].render(ctx)
        except kmp.ActionError as e:
            return {"error": str(e)}
        except Exception as e:      # kept as the answer
            return {"exception": "%s: %s" % (type(e).__name__, e)}
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        return {"lines": lines, "remote": remote}


def all_cases():
    """[section, macro, params, printer name] in a fixed order"""
    cases = []
    for name in sorted(CALLS):
        plist, names = CALLS[name]
        for params in plist:
            for pn in names:
                cases.append(["gcode_macro", name, params, pn])
    for name in sorted(DELAYED):
        plist, names = DELAYED[name]
        for params in plist:
            for pn in names:
                cases.append(["delayed_gcode", name, params, pn])
    return cases


def macros_record(printer_states, transform=None, cfg=None):
    r = Renderer(cfg)
    out = []
    for section, name, params, pn in all_cases():
        p = copy.deepcopy(printer_states[pn])
        if transform is not None:
            p = transform(p)
        out.append([section, name, params, pn,
                    r(section, name, params, p)])
    return out


# The Moonraker part: what it writes on Kiln OS's defaults

def component_module():
    spec = importlib.util.spec_from_file_location(
        "kiln_macro_pack_golden", os.path.join(
            kmp.PLUGIN, "moonraker", "components", "kiln_macro_pack.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ui_starts():
    """Fluidd's and Mainsail's settings at the first start with the pack:
    as Kiln OS leaves them (test_component.py's stand-ins), and empty"""
    spec = importlib.util.spec_from_file_location(
        "test_component_golden", os.path.join(HERE, "test_component.py"))
    tc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tc)
    return {"fluidd": {"kiln": tc.s66_fluidd(),
                       "empty": {"stored": [], "categories": []}},
            "mainsail": {"simple": tc.s66_mainsail(),
                         "kiln_groups": tc.s66_mainsail_groups(),
                         "empty": {}}}


def ui_record(mod, starts, spec):
    """Each start's settings after one apply (and the pack's record)"""
    out = {}
    for name, cur in starts["fluidd"].items():
        rec = mod.new_record()
        new, notes = mod.fluidd_apply(copy.deepcopy(cur), rec, spec)
        out["fluidd/" + name] = {"settings": new, "record": rec["fluidd"],
                                 "notes": notes}
    for name, cur in starts["mainsail"].items():
        rec = mod.new_record()
        new, notes = mod.mainsail_apply(copy.deepcopy(cur), rec, spec)
        out["mainsail/" + name] = {"settings": new,
                                   "record": rec["mainsail"],
                                   "notes": notes}
    return out


def write():
    # Through JSON first: the replay reads them back from the record
    states = json.loads(json.dumps(printers()))
    mod = component_module()
    starts = json.loads(json.dumps(ui_starts()))
    data = {
        "_comment": "tests/golden.py --write, from kiln-macro-pack 1.4.0: "
                    "the AD5X's answers that 1.5.0 and later keep",
        "printers": states,
        "macros": macros_record(states),
        "ui_starts": starts,
        "ui": ui_record(mod, starts, mod.load_spec()),
    }
    os.makedirs(os.path.dirname(RECORD), exist_ok=True)
    with open(RECORD, "w") as f:
        json.dump(data, f, indent=1, sort_keys=True)
        f.write("\n")
    print("wrote %s: %d macro calls, %d UI starts" % (
        RECORD, len(data["macros"]), len(data["ui"])))


def load():
    with open(RECORD) as f:
        return json.load(f)


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        write()
    else:
        print(__doc__)
        sys.exit(2)
