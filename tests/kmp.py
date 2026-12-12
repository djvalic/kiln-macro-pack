"""Shared by the tests: plugin.cfg read as Klipper reads it, a macro
rendered as Klipper renders it (Jinja with Klipper's delimiters, in a
sandbox), and each output line parsed as Klipper's G-code reader does.

Not a test itself (no test_ prefix).
"""
import ast
import configparser
import copy
import os
import re
import shlex

from jinja2.sandbox import SandboxedEnvironment

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(PLUGIN, "plugin.cfg")


class ActionError(Exception):
    pass


def read_cfg(path=CFG):
    """Klipper's configfile: every line cut at its first '#' (anywhere,
    also inside a macro's Jinja string), then RawConfigParser with ';'
    and '#' comments after whitespace inside a value"""
    cfg = configparser.RawConfigParser(
        strict=False, inline_comment_prefixes=(";", "#"))
    with open(path) as f:
        text = "\n".join(l.split("#", 1)[0] for l in f.read().split("\n"))
    cfg.read_string(text, path)
    return cfg


CONFIG = read_cfg()


def macro_vars(name):
    """A macro's variable_* values as Klipper exposes them"""
    sec = "gcode_macro " + name
    out = {}
    for k, v in CONFIG.items(sec):
        if k.startswith("variable_"):
            out[k[len("variable_"):]] = ast.literal_eval(v)
    return out


def raise_error(msg):
    raise ActionError(msg)


# Klipper's gcode.py: the command, then args without # * ;, then shlex
EXTENDED = re.compile(r'^\s*(?:N[0-9]+\s*)?(?P<cmd>[a-zA-Z_][a-zA-Z0-9_]*)'
                      r'(?:\s+|$)(?P<args>[^#*;]*?)\s*(?:[#*;].*)?$')
TRADITIONAL = re.compile(r'^([A-Z])([-+]?[0-9.]*)$')


def parse(line):
    """(COMMAND, {PARAM: value}) as Klipper reads LINE; raises ValueError
    for what Klipper would cut or refuse"""
    if any(c in line for c in "#;*"):
        raise ValueError("Klipper cuts the line at # ; *: %r" % (line,))
    m = EXTENDED.match(line)
    if not m:
        raise ValueError("not a command: %r" % (line,))
    cmd = m.group("cmd").upper()
    args = m.group("args")
    # G1 X10 style
    if re.match(r'^[GMT][0-9]+$', cmd):
        params = {}
        for word in args.split():
            t = TRADITIONAL.match(word.upper())
            if not t:
                raise ValueError("bad word %r in %r" % (word, line))
            params[t.group(1)] = t.group(2)
        return cmd, params
    params = {}
    for earg in shlex.split(args):
        if "=" not in earg:
            raise ValueError("malformed %r in %r" % (earg, line))
        k, v = earg.split("=", 1)
        params[k.upper()] = v
    return cmd, params


def base_printer():
    """An idle AD5X as the macros see it (one extruder, a heated bed)"""
    return {
        "print_stats": {"state": "standby"},
        "toolhead": {"homed_axes": "xyz",
                     "position": {"x": 100., "y": 100., "z": 10.},
                     "axis_maximum": {"z": 230.}, "extruder": "extruder"},
        "configfile": {"settings": {
            "extruder": {"max_temp": 350., "min_extrude_temp": 170.},
            "heater_bed": {"max_temp": 130.}}},
        "extruder": {"target": 0., "temperature": 25.},
        "heater_bed": {"target": 0., "temperature": 25., "power": 0.},
        "ifs": {"channel": 2},
        "ifs_materials": {"slots": {
            "1": {"type": "PLA", "color": "#FF0000", "temp": 215.,
                  "bed_temp": None},
            "2": {"type": "PETG", "color": "#00FF00", "temp": 245.,
                  "bed_temp": 80},
            "3": {"type": "", "color": "", "temp": 0., "bed_temp": None},
            "4": {"type": "ABS", "color": "#000000", "temp": 0.,
                  "bed_temp": None}}},
        "led chamber_led": {"color_data": [[0., 0., 0., 0.]]},
        "save_variables": {"variables": {}},
        "gcode_macro _PURGE_BOX_POS": {"dx": 0., "dy": 0., "x": 52.5,
                                       "y": 229.},
        "gcode_macro KILN_PREHEAT": macro_vars("KILN_PREHEAT"),
        "gcode_macro _KILN_MACRO_PACK_LIGHT_STATE":
            macro_vars("_KILN_MACRO_PACK_LIGHT_STATE"),
        "ad5x_nozzle": {"size": 0.4, "sizes": [0.2, 0.25, 0.4, 0.6, 0.8, 1.0]},
        "ad5x_resume": {"available": False, "file": "", "z": 0., "time": 0.},
    }


class Run:
    """One render: the lines, parsed, and remote method calls"""
    def __init__(self, lines, remote):
        self.lines = lines
        self.cmds = [parse(l) for l in lines]
        self.remote = remote

    def names(self):
        return [c for c, _ in self.cmds]

    def find(self, cmd):
        return [p for c, p in self.cmds if c == cmd.upper()]

    def text(self):
        return "\n".join(self.lines)


def render(name, params=None, printer=None, section="gcode_macro"):
    """Render macro NAME with PARAMS (strings, as Klipper passes them) on
    PRINTER; returns a Run, or raises ActionError"""
    sec = CONFIG.get("%s %s" % (section, name), "gcode")
    remote = []
    ctx = {"params": {k.upper(): str(v) for k, v in (params or {}).items()},
           "printer": printer if printer is not None else base_printer(),
           "action_raise_error": raise_error,
           "action_respond_info": lambda msg: "",
           "action_call_remote_method":
               lambda method, **kw: remote.append((method, kw)) or ""}
    env = SandboxedEnvironment("{%", "%}", "{", "}")
    out = env.from_string(sec).render(ctx)
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return Run(lines, remote)


def printer_with(**changes):
    """base_printer() with changes by path, keys joined with "|":
    printer_with(**{"print_stats|state": "printing"}); DELETE drops one"""
    p = copy.deepcopy(base_printer())
    for path, value in changes.items():
        keys = path.split("|")
        d = p
        for k in keys[:-1]:
            d = d[k]
        if value is DELETE:
            d.pop(keys[-1], None)
        else:
            d[keys[-1]] = value
    return p


DELETE = object()
