# kiln-macro-pack: the pack's groups in Fluidd's and Mainsail's macro
# panels.
#
# At each Moonraker start (enabling the plugin restarts Moonraker, before
# the web pages reconnect and read their settings again) the groups in
# ui-groups.json are merged into what the two web interfaces keep in
# Moonraker's database, never over it:
#
# - Fluidd 1.38, namespace fluidd, key macros: {stored: [{name, alias,
#   visible, disabledWhilePrinting, color, categoryId, order}],
#   categories: [{id, name}], expanded: [...]}. A group uses Kiln OS's own
#   category of that kind when it is there (S66ad5x-fluidd-defaults: ad5x-
#   light, ad5x-ifs, ...), else a category of the pack's
#   (kiln-macro-pack-<group>). A macro gets an entry only when it has none:
#   where you or Kiln OS put a macro stays.
# - Mainsail 2.19, namespace mainsail, key macros: {mode, hiddenMacros,
#   macrogroups: {<id>: {name, color, colorCustom, showInStandby,
#   showInPause, showInPrinting, macros: [{pos, name, color, showInStandby,
#   showInPrinting, showInPause}]}}}. The same as in Fluidd: a group uses
#   Kiln OS's own group of that kind when it is there (from v1.0.2 Kiln OS
#   gives Mainsail the same groups and ids as Fluidd), else a group of the
#   pack's (kiln-macro-pack-<group>, not made when it would be empty or you
#   have a group of that name). A macro is added only when no group has it
#   and it isn't hidden; Kiln OS's Uncategorized group doesn't count (in
#   Fluidd that is no category), and the macro moves out of it. The mode is left as it is: simple mode lists every
#   macro in one panel, the groups show in expert mode.
#
# Each group and macro is offered once. What the pack wrote is kept in its
# own namespace (kiln_macro_pack, key installed), so a later start adds only
# what a newer version brings, and what you deleted or moved doesn't come
# back. Fluidd drops keys it doesn't know when it saves an entry, so the
# pack can't mark its entries there; the record is how it knows them.
#
# KILN_MACRO_PACK_UI ACTION=status|apply|remove (remote method
# kiln_macro_pack_ui) answers in the console. remove takes out what the pack
# wrote and is still as it wrote it (a category you renamed or put your own
# macros in, a group you changed, an entry you edited stay), and forgets
# the record: run it before disabling the plugin. A plugin that is off runs
# nothing; what it leaves is not drawn anyway (both interfaces skip a
# category or group without a macro that exists).
#
# Anything that doesn't look like the shapes above (another version of the
# web interface) is left alone, with a line in the log and in status.
#
# A macro of ui-groups.json may name what it needs ("needs": feature
# names). Before each apply the pack asks Kiln OS what this printer has
# (GET /machine/kiln_os/info, in Moonraker) and offers only the macros
# whose needs hold (filter_spec): a printer without a chamber light gets
# no light buttons. A need is a kiln_os feature name (OS_FEATURES, from
# docs/api.md: "soak", "ifs") or a device feature name (device.features,
# docs/devices.md: "light.chamber", "camera"). Without the info (an older
# Kiln OS, or kiln_os not answering) every macro is offered, as before; a
# device feature name the image doesn't list is taken as there (a registry
# older than the name); one the printer finds at start and hasn't yet
# (device.pending) waits for a later start. A macro left out isn't
# recorded as offered, so it comes once the printer has what it needs.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import asyncio
import copy
import json
import logging
import os
import pathlib
import re
import time
from typing import Any, Dict, List, Optional, Tuple

NS = "kiln_macro_pack"
REMOTE = "kiln_macro_pack_ui"
SPEC = pathlib.Path(__file__).resolve().parents[2] / "ui-groups.json"
OWN_CATEGORY = "kiln-macro-pack-"
# Kiln OS's Mainsail group for the macros in no group (Fluidd's
# Uncategorized, which in Fluidd is no category at all): a macro there
# counts as not placed, and moves out when the pack places it
UNCATEGORIZED = "ad5x-other"
# Fluidd entry fields compared to tell whether you changed an entry (order
# moves whenever any macro is dragged, so it doesn't count)
FLUIDD_FIELDS = ("name", "alias", "visible", "disabledWhilePrinting",
                 "color", "categoryId")
# Mainsail's dashboard layouts (its own groupDelete cleans the same ones)
MAINSAIL_LAYOUTS = ("mobileLayout", "tabletLayout1", "tabletLayout2",
                    "desktopLayout1", "desktopLayout2", "widescreenLayout1",
                    "widescreenLayout2", "widescreenLayout3")
# Fluidd and Mainsail write their settings after they connect; at a boot
# S66ad5x-fluidd-defaults writes Kiln's defaults a little after Moonraker
# starts. Without settings yet, look again this often, this many times.
RETRY_S = 10.
RETRIES = 36
# What this printer has: kiln_os's info endpoint, called inside Moonraker
KILN_INFO_METHOD = "machine.kiln_os.info"
# kiln_os's feature names (docs/api.md, "Feature names"); any other need is
# a device feature (docs/devices.md, "Feature names")
OS_FEATURES = ("ifs", "soak", "setup_wizard", "plugins", "kernel_retry",
               "boot_recovery", "return_stock", "3mf_upload", "print_error",
               "updates", "lane_data", "memory_mode", "ifs_firmware",
               "webui", "kiln_host")

# Camera (KILN_CAMERA_*): Kiln OS runs one ustreamer per USB camera
# (S64ad5x-camera), camera n on 127.0.0.1:8089+n, at most two; its
# /snapshot is a JPEG, its /state a JSON. The cameras are started,
# stopped and restarted as Moonraker's service "ad5x-camera" through Kiln
# OS's root agent (the provider kiln_agent), which refuses while a print
# may run.
CAMERA_REMOTE = "kiln_macro_pack_camera"
CAMERA_PORTS = {1: 8090, 2: 8091}
CAMERA_SERVICE = "ad5x-camera"
# Snapshots: in the config folder (Fluidd and Mainsail list and download
# it), only the newest SNAP_KEEP of the pack's own files kept
SNAP_DIR = "snapshots"
SNAP_KEEP = 50
SNAP_NAME = re.compile(r"^\d{8}-\d{6}(-[A-Za-z0-9_.-]+)?-cam[12]\.jpg$")
# The chamber light needs a moment before the camera sees it (auto
# exposure)
LIGHT_SETTLE_S = 2.0
CAMERA_AUTO = ("off", "end", "first_layer", "both")


def load_spec(path: pathlib.Path = SPEC) -> Dict[str, Any]:
    with open(path) as f:
        spec = json.load(f)
    if not isinstance(spec.get("groups"), list):
        raise ValueError("ui-groups.json: no groups")
    return spec


def need_state(name: str, info: Dict[str, Any]) -> str:
    """'yes', 'no' or 'wait' (found at start, not yet) for one need on the
    printer kiln_os's INFO describes"""
    if name in OS_FEATURES:
        feats = info.get("features")
        if not isinstance(feats, list):
            return "yes"
        return "yes" if name in feats else "no"
    dev = info.get("device")
    feats = dev.get("features") if isinstance(dev, dict) else None
    if not isinstance(feats, dict):
        return "yes"            # no device.json: the AD5X, as before
    if name in (dev.get("pending") or []):
        return "wait"
    if name not in feats:
        return "yes"            # a name newer than this image's registry
    return "yes" if feats[name] is True else "no"


def filter_spec(spec: Dict[str, Any], info: Any
                ) -> Tuple[Dict[str, Any], Dict[str, List[str]]]:
    """SPEC with only the macros whose needs hold on the printer INFO (GET
    /machine/kiln_os/info's answer) describes, and a group whose macros
    are all left out left out too. INFO None (or not an object): SPEC as
    it is. Returns it and {"hidden": ["MACRO (needs a, b)"], "waiting":
    [...]}, the macros left out because the printer lacks a need, and
    those waiting for one the printer hasn't found yet."""
    left: Dict[str, List[str]] = {"hidden": [], "waiting": []}
    if not isinstance(info, dict):
        return spec, left
    groups = []
    for g in spec.get("groups", []):
        keep = []
        for m in g.get("macros", []):
            states = {n: need_state(n, info) for n in m.get("needs") or ()}
            lacks = [n for n, s in states.items() if s == "no"]
            wait = [n for n, s in states.items() if s == "wait"]
            if lacks:
                left["hidden"].append("%s (needs %s)" % (
                    m["macro"], ", ".join(lacks)))
            elif wait:
                left["waiting"].append("%s (needs %s)" % (
                    m["macro"], ", ".join(wait)))
            else:
                keep.append(m)
        if keep or not g.get("macros"):
            groups.append(g if len(keep) == len(g.get("macros", []))
                          else dict(g, macros=keep))
    return dict(spec, groups=groups), left


def new_record() -> Dict[str, Any]:
    return {"version": 1,
            "fluidd": {"categories": {}, "group_category": {}, "stored": {},
                       "offered": [], "offered_groups": [], "colored": False},
            "mainsail": {"groups": {}, "group_key": {}, "placed": {},
                         "offered": [], "offered_groups": [],
                         "colored": False}}


def fix_record(rec: Any) -> Dict[str, Any]:
    """REC as saved, with any part missing filled in (an older or a
    damaged record)"""
    out = new_record()
    if isinstance(rec, dict):
        for ui in ("fluidd", "mainsail"):
            part = rec.get(ui)
            if isinstance(part, dict):
                for k, v in out[ui].items():
                    if isinstance(part.get(k), type(v)):
                        out[ui][k] = part[k]
    return out


# Fluidd

def fluidd_shape_ok(cur: Any) -> bool:
    if not isinstance(cur, dict):
        return False
    stored = cur.get("stored", [])
    cats = cur.get("categories", [])
    return (isinstance(stored, list) and isinstance(cats, list)
            and all(isinstance(e, dict) and isinstance(e.get("name"), str)
                    for e in stored)
            and all(isinstance(c, dict) and isinstance(c.get("id"), str)
                    for c in cats))


def fluidd_apply(cur: Dict[str, Any], rec: Dict[str, Any],
                 spec: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """CUR (Fluidd's macros) with what the pack still has to offer added;
    REC is updated in place. Returns the new value and what was done."""
    cur = copy.deepcopy(cur)
    stored = cur.setdefault("stored", [])
    cats = cur.setdefault("categories", [])
    expanded = cur.get("expanded")
    r = rec["fluidd"]
    names = {e["name"].lower() for e in stored}
    cat_ids = [c["id"] for c in cats]
    added_cats, added = 0, 0
    for g in spec["groups"]:
        gid = g["id"]
        if gid not in r["offered_groups"]:
            reuse = g.get("fluidd_category")
            if reuse and reuse in cat_ids:
                cid = reuse
            else:
                cid = OWN_CATEGORY + gid
                if cid not in cat_ids:
                    cats.append({"id": cid, "name": g["name"]})
                    cat_ids.append(cid)
                    r["categories"][cid] = g["name"]
                    added_cats += 1
                    if isinstance(expanded, list):
                        expanded.append(len(cats) - 1)
            r["group_category"][gid] = cid
            r["offered_groups"].append(gid)
        cid = r["group_category"].get(gid)
        orders = [e.get("order") for e in stored
                  if e.get("categoryId") == cid
                  and isinstance(e.get("order"), int)]
        order = max(orders) + 1 if orders else 0
        for m in g["macros"]:
            key = m["macro"].lower()
            if key in r["offered"]:
                continue
            r["offered"].append(key)
            # A category you deleted since: the macro stays uncategorised
            if key in names or cid not in cat_ids:
                continue
            entry = {"name": key, "alias": m.get("label", ""),
                     "visible": True,
                     "disabledWhilePrinting": bool(m.get("idle_only")),
                     "color": g.get("color", ""), "categoryId": cid,
                     "order": order}
            order += 1
            stored.append(entry)
            names.add(key)
            r["stored"][key] = {k: entry[k] for k in FLUIDD_FIELDS}
            added += 1
    # Pack 1.2 colours, once, on the entries an older pack wrote that are
    # still as it wrote them (colourless)
    recolored = 0
    if not r["colored"]:
        color_of = {m["macro"].lower(): g.get("color", "")
                    for g in spec["groups"] for m in g["macros"]}
        for e in stored:
            key = e.get("name", "").lower()
            mine = r["stored"].get(key)
            if (mine is not None and not e.get("color") and color_of.get(key)
                    and all(e.get(k) == mine[k] for k in FLUIDD_FIELDS)):
                e["color"] = color_of[key]
                mine["color"] = e["color"]
                recolored += 1
        r["colored"] = True
    notes = []
    if added_cats or added:
        notes.append("Fluidd: %d categories and %d macros added"
                     % (added_cats, added))
    if recolored:
        notes.append("Fluidd: %d buttons coloured" % (recolored,))
    return cur, notes


def fluidd_remove(cur: Dict[str, Any], rec: Dict[str, Any]
                  ) -> Tuple[Dict[str, Any], List[str]]:
    """CUR without the pack's entries and categories that are still as it
    wrote them."""
    cur = copy.deepcopy(cur)
    r = rec["fluidd"]
    stored = cur.get("stored", [])
    cats = cur.get("categories", [])
    keep, removed, kept = [], 0, 0
    for e in stored:
        mine = r["stored"].get(e.get("name", "").lower())
        if mine is not None and all(e.get(k) == mine[k]
                                    for k in FLUIDD_FIELDS):
            removed += 1
            continue
        if mine is not None:
            kept += 1
        keep.append(e)
    gone_cats, kept_cats, new_cats = 0, 0, []
    for i, c in enumerate(cats):
        name = r["categories"].get(c.get("id"))
        if name is None:
            new_cats.append(c)
            continue
        used = any(e.get("categoryId") == c["id"] for e in keep)
        if c.get("name") == name and not used:
            gone_cats += 1
            continue
        kept_cats += 1
        new_cats.append(c)
    if len(new_cats) != len(cats):
        # Panels open by position: start again with all open, as Fluidd
        # does for new settings
        cur["expanded"] = list(range(len(new_cats) + 1))
    cur["stored"] = keep
    cur["categories"] = new_cats
    notes = ["Fluidd: %d categories and %d macros removed" % (gone_cats,
                                                              removed)]
    if kept or kept_cats:
        notes.append("Fluidd: kept what you changed: %d categories, "
                     "%d macros" % (kept_cats, kept))
    return cur, notes


# Mainsail

def mainsail_shape_ok(cur: Any) -> bool:
    if not isinstance(cur, dict):
        return False
    groups = cur.get("macrogroups", {})
    return isinstance(groups, dict) and all(
        isinstance(g, dict) and isinstance(g.get("macros", []), list)
        for g in groups.values())


def mainsail_group(g: Dict[str, Any], macros: List[Dict[str, Any]]
                   ) -> Dict[str, Any]:
    look = ({"color": "custom", "colorCustom": g["color"]} if g.get("color")
            else {"color": "primary", "colorCustom": "#fff"})
    return {"name": g["name"], **look, "showInStandby": True,
            "showInPause": True, "showInPrinting": True,
            "macros": [mainsail_macro(m, i + 1) for i, m in enumerate(macros)]}


def mainsail_macro(m: Dict[str, Any], pos: int) -> Dict[str, Any]:
    busy_ok = not m.get("idle_only")
    return {"pos": pos, "name": m["macro"], "color": "group",
            "showInStandby": True, "showInPrinting": busy_ok,
            "showInPause": busy_ok}


def mainsail_apply(cur: Dict[str, Any], rec: Dict[str, Any],
                   spec: Dict[str, Any]
                   ) -> Tuple[Dict[str, Any], List[str]]:
    """CUR (Mainsail's macros) with what the pack still has to offer added,
    the same way as in Fluidd: a group uses Kiln OS's own group of that
    kind when it is there (S66ad5x-fluidd-defaults gives Mainsail the same
    ids as Fluidd's categories), else a group of the pack's
    (kiln-macro-pack-<group>); a macro is added only when no group has it
    and it isn't hidden. REC is updated in place."""
    cur = copy.deepcopy(cur)
    groups = cur.setdefault("macrogroups", {})
    r = rec["mainsail"]
    have = {str(x.get("name", "")).lower() for k, g in groups.items()
            if k != UNCATEGORIZED for x in (g.get("macros") or [])}
    have |= {str(n).lower() for n in cur.get("hiddenMacros") or []}
    taken = {str(g.get("name", "")).strip().lower() for g in groups.values()}
    made, added, skipped = 0, 0, []
    for g in spec["groups"]:
        gid = g["id"]
        new = [m for m in g["macros"] if m["macro"].lower() not in r["offered"]]
        r["offered"].extend(m["macro"].lower() for m in new)
        todo = [m for m in new if m["macro"].lower() not in have]
        if gid not in r["offered_groups"]:
            r["offered_groups"].append(gid)
            reuse = g.get("fluidd_category")
            if reuse and reuse in groups:
                key = reuse
            else:
                key = OWN_CATEGORY + gid
                if key not in groups:
                    if not todo:
                        continue        # all its macros are placed already
                    if g["name"].strip().lower() in taken:
                        skipped.append(g["name"])
                        continue
                    groups[key] = mainsail_group(g, [])
                    r["groups"][key] = {"gid": gid, "written": None}
                    taken.add(g["name"].strip().lower())
                    made += 1
            r["group_key"][gid] = key
        key = r["group_key"].get(gid)
        if not key or key not in groups or not todo:
            continue
        grp = groups[key]
        own = key in r["groups"]
        # The pack's own group still as it wrote it stays the pack's
        # (remove takes it out), new macros and all
        untouched = own and r["groups"][key].get("written") in (None, grp)
        macros = grp.setdefault("macros", [])
        pos = max([x.get("pos", 0) for x in macros] + [0])
        for m in todo:
            pos += 1
            entry = mainsail_macro(m, pos)
            macros.append(entry)
            have.add(m["macro"].lower())
            _take_out(groups.get(UNCATEGORIZED), m["macro"].lower())
            added += 1
            if not own:
                r["placed"][m["macro"].lower()] = {
                    "group": key, "written": dict(entry)}
        if untouched:
            r["groups"][key]["written"] = copy.deepcopy(grp)
    # Pack 1.2 colours, once, on the pack's own groups an older pack wrote
    # that are still as it wrote them
    recolored = 0
    if not r["colored"]:
        color_of = {g["id"]: g.get("color", "") for g in spec["groups"]}
        for key, info in r["groups"].items():
            grp = groups.get(key)
            color = color_of.get(info.get("gid"))
            if (grp is not None and color and grp.get("color") != "custom"
                    and grp == info.get("written")):
                grp["color"], grp["colorCustom"] = "custom", color
                info["written"] = copy.deepcopy(grp)
                recolored += 1
        r["colored"] = True
    notes = []
    if made or added:
        notes.append("Mainsail: %d groups and %d macros added"
                     % (made, added))
    if recolored:
        notes.append("Mainsail: %d groups coloured" % (recolored,))
    if skipped:
        notes.append("Mainsail: you have groups named %s already: left as "
                     "they are" % (", ".join(skipped),))
    return cur, notes


def _take_out(grp: Any, name: str) -> None:
    """NAME out of GRP (a Mainsail group, or None), the rest renumbered"""
    if not isinstance(grp, dict):
        return
    macros = grp.get("macros") or []
    rest = sorted((x for x in macros
                   if str(x.get("name", "")).lower() != name),
                  key=lambda x: x.get("pos", 0))
    if len(rest) != len(macros):
        grp["macros"] = [dict(x, pos=i + 1) for i, x in enumerate(rest)]


def _same_macro(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """A Mainsail group entry as the pack wrote it (pos moves when any
    macro in the group is removed or dragged, so it doesn't count)"""
    return ({k: v for k, v in a.items() if k != "pos"}
            == {k: v for k, v in b.items() if k != "pos"})


def mainsail_remove(cur: Dict[str, Any], dashboard: Any,
                    rec: Dict[str, Any]
                    ) -> Tuple[Dict[str, Any], Any, List[str]]:
    """CUR and DASHBOARD (Mainsail's dashboard settings, or None) without
    the pack's groups and the macros it put into Kiln OS's groups, where
    they are still as it wrote them."""
    cur = copy.deepcopy(cur)
    groups = cur.get("macrogroups", {})
    gone, kept = [], 0
    for gkey, info in rec["mainsail"]["groups"].items():
        if gkey not in groups:
            continue
        if groups[gkey] == info.get("written"):
            del groups[gkey]
            gone.append(gkey)
        else:
            kept += 1
    removed, kept_m = 0, 0
    for name, info in rec["mainsail"]["placed"].items():
        grp = groups.get(info.get("group"))
        if not isinstance(grp, dict):
            continue
        macros = grp.get("macros") or []
        hit = [x for x in macros if str(x.get("name", "")).lower() == name]
        if not hit:
            continue
        if not _same_macro(hit[0], info.get("written") or {}):
            kept_m += 1
            continue
        rest = sorted((x for x in macros if x is not hit[0]),
                      key=lambda x: x.get("pos", 0))
        grp["macros"] = [dict(x, pos=i + 1) for i, x in enumerate(rest)]
        removed += 1
    if gone and isinstance(dashboard, dict):
        dashboard = copy.deepcopy(dashboard)
        names = {"macrogroup_" + k for k in gone}
        for lay in MAINSAIL_LAYOUTS:
            panels = dashboard.get(lay)
            if isinstance(panels, list):
                dashboard[lay] = [p for p in panels if not (
                    isinstance(p, dict) and p.get("name") in names)]
    notes = ["Mainsail: %d groups and %d macros removed" % (len(gone),
                                                          removed)]
    if kept or kept_m:
        notes.append("Mainsail: kept what you changed: %d groups, "
                     "%d macros" % (kept, kept_m))
    return cur, dashboard, notes


def status_lines(fl: Any, ms: Any, rec: Dict[str, Any],
                 spec: Dict[str, Any],
                 left: Optional[Dict[str, List[str]]] = None) -> List[str]:
    lines = []
    f = rec["fluidd"]
    if fl is None:
        lines.append("Fluidd: no macro settings yet (open Fluidd once)")
    elif not fluidd_shape_ok(fl):
        lines.append("Fluidd: its macro settings are not as Fluidd 1.38 "
                     "keeps them: left alone")
    else:
        names = {e["name"].lower() for e in fl.get("stored", [])}
        mine = sum(1 for k in f["stored"] if k in names)
        lines.append("Fluidd: %d macros placed by the pack, %d categories "
                     "of its own" % (mine, len(f["categories"])))
    m = rec["mainsail"]
    if ms is None:
        lines.append("Mainsail: no macro settings yet (open Mainsail once)")
    elif not mainsail_shape_ok(ms):
        lines.append("Mainsail: its macro settings are not as Mainsail 2.19 "
                     "keeps them: left alone")
    else:
        there = [k for k in m["groups"] if k in ms.get("macrogroups", {})]
        lines.append("Mainsail: %d macros placed by the pack, %d groups of "
                     "its own" % (len(m["placed"]), len(there)))
        if ms.get("mode", "simple") != "expert":
            lines.append("Mainsail is in simple mode: one Macros panel with "
                         "every macro. To see the groups: Settings > Macros, "
                         "Management: Expert")
    if not (f["offered"] or m["offered"]):
        lines.append("Nothing applied yet: KILN_MACRO_PACK_UI ACTION=apply")
    left = left or {}
    if left.get("hidden"):
        lines.append("Left out, this printer doesn't have what they need: "
                     + "; ".join(left["hidden"]))
    if left.get("waiting"):
        lines.append("Waiting for the printer to find what they need: "
                     + "; ".join(left["waiting"]))
    return lines


# Camera

def snap_name(when: float, cam: int, tag: str = "") -> str:
    """The snapshot's file name: time, then TAG (the print's name and the
    moment, made safe for a file name), then the camera"""
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(when))
    tag = re.sub(r"[^A-Za-z0-9_.-]+", "_", tag).strip("._-")[:60]
    return "%s%s-cam%d.jpg" % (stamp, "-" + tag if tag else "", cam)


def prune_snapshots(folder: pathlib.Path, keep: int = SNAP_KEEP
                    ) -> List[str]:
    """Delete the pack's oldest snapshots (by name: they start with the
    time) beyond KEEP; other files in the folder are never touched"""
    try:
        mine = sorted(f.name for f in folder.iterdir()
                      if f.is_file() and SNAP_NAME.match(f.name))
    except OSError:
        return []
    gone = mine[:-keep] if len(mine) > keep else []
    for name in gone:
        try:
            (folder / name).unlink()
        except OSError:
            pass
    return gone


def camera_line(cam: int, st: Any) -> str:
    """One console line for camera CAM from its ustreamer /state (None:
    no answer)"""
    if not isinstance(st, dict) or not st.get("ok"):
        return "Camera %d: not running" % (cam,)
    r = st.get("result") or {}
    src = r.get("source") or {}
    res = src.get("resolution") or {}
    clients = (r.get("stream") or {}).get("clients", 0)
    return ("Camera %d: %s, %sx%s, %s fps set, %s fps from the camera, "
            "%s watching" % (cam, "on" if src.get("online") else
                             "running but no picture",
                             res.get("width", "?"), res.get("height", "?"),
                             src.get("desired_fps", "?"),
                             src.get("captured_fps", "?"), clients))


def camera_auto(value: Any) -> Dict[str, Any]:
    """The saved KILN_CAMERA_AUTO setting, checked"""
    out = {"snap": "off", "light": False}
    if isinstance(value, dict):
        if value.get("snap") in CAMERA_AUTO:
            out["snap"] = value["snap"]
        out["light"] = bool(value.get("light"))
    return out


class MacroPack:
    def __init__(self, config: Any) -> None:
        self.server = config.get_server()
        self.lock = asyncio.Lock()
        self.retry_task: Optional[asyncio.Task] = None
        self.last_notes: List[str] = []
        # The macros the last apply left out for this printer (filter_spec)
        self.left_out: Dict[str, List[str]] = {"hidden": [], "waiting": []}
        try:
            self.spec = load_spec()
        except Exception:
            logging.exception("kiln_macro_pack: ui-groups.json")
            self.spec = {"groups": []}
        self.db = self.server.lookup_component("database", None)
        if self.db is not None:
            try:
                # Clients may read it; only this component writes it
                self.db.register_local_namespace(NS)
            except Exception:
                logging.exception("kiln_macro_pack: database namespace")
        self.server.register_remote_method(REMOTE, self._remote_ui)
        self.server.register_remote_method(CAMERA_REMOTE,
                                           self._remote_camera)
        self.http = self.server.lookup_component("http_client", None)
        self.auto = camera_auto(None)
        self.layer_done = False
        self.job_name = ""
        self.snap_lock = asyncio.Lock()
        self.server.register_event_handler("job_state:state_changed",
                                           self._on_job_state)
        self.server.register_event_handler("job_state:layer_changed",
                                           self._on_layer)

    async def component_init(self) -> None:
        # Never stops Moonraker: a failure is a log line
        if self.db is not None:
            try:
                self.auto = camera_auto(await self._get(NS, "camera_auto"))
            except Exception:
                logging.exception("kiln_macro_pack: camera_auto")
        try:
            missing = await self.apply()
        except Exception:
            logging.exception("kiln_macro_pack: apply")
            return
        if missing:
            self.retry_task = asyncio.create_task(self._retry())

    async def close(self) -> None:
        if self.retry_task is not None:
            self.retry_task.cancel()

    async def _retry(self) -> None:
        for _ in range(RETRIES):
            await asyncio.sleep(RETRY_S)
            try:
                if not await self.apply():
                    return
            except Exception:
                logging.exception("kiln_macro_pack: apply")
                return

    async def _get(self, ns: str, key: str) -> Any:
        return await self.db.get_item(ns, key, None)

    async def _kiln_info(self) -> Optional[Dict[str, Any]]:
        """GET /machine/kiln_os/info's answer, or None (an older Kiln OS,
        kiln_os not loaded or not answering): every macro is offered then"""
        it = self.server.lookup_component("internal_transport", None)
        if it is None:
            return None
        try:
            info = await it.call_method(KILN_INFO_METHOD)
        except Exception as e:
            logging.info("kiln_macro_pack: no kiln_os info (%s): every "
                         "macro offered", e)
            return None
        return info if isinstance(info, dict) else None

    async def apply(self) -> List[str]:
        """Merge what is still to offer; returns the interfaces that have
        no settings yet (looked at again later)."""
        if self.db is None:
            return []
        async with self.lock:
            spec, self.left_out = filter_spec(self.spec,
                                              await self._kiln_info())
            for line in self.left_out["hidden"]:
                logging.info("kiln_macro_pack: left out for this printer: "
                             "%s", line)
            rec = fix_record(await self._get(NS, "installed"))
            missing, notes = [], []
            fl = await self._get("fluidd", "macros")
            if fl is None:
                missing.append("fluidd")
            elif fluidd_shape_ok(fl):
                new, n = fluidd_apply(fl, rec, spec)
                if new != fl:
                    await self.db.insert_item("fluidd", "macros", new)
                notes += n
            else:
                logging.info("kiln_macro_pack: Fluidd's macro settings "
                             "look different: left alone")
            ms = await self._get("mainsail", "macros")
            if ms is None:
                missing.append("mainsail")
            elif mainsail_shape_ok(ms):
                new, n = mainsail_apply(ms, rec, spec)
                if new != ms:
                    await self.db.insert_item("mainsail", "macros", new)
                notes += n
            else:
                logging.info("kiln_macro_pack: Mainsail's macro settings "
                             "look different: left alone")
            await self.db.insert_item(NS, "installed", rec)
            for line in notes:
                logging.info("kiln_macro_pack: %s", line)
            self.last_notes = notes
            return missing

    async def remove(self) -> List[str]:
        if self.db is None:
            return ["Moonraker's database is not available"]
        async with self.lock:
            rec = fix_record(await self._get(NS, "installed"))
            notes = []
            fl = await self._get("fluidd", "macros")
            if fl is not None and fluidd_shape_ok(fl):
                new, n = fluidd_remove(fl, rec)
                if new != fl:
                    await self.db.insert_item("fluidd", "macros", new)
                notes += n
            ms = await self._get("mainsail", "macros")
            if ms is not None and mainsail_shape_ok(ms):
                dash = await self._get("mainsail", "dashboard")
                new, ndash, n = mainsail_remove(ms, dash, rec)
                if new != ms:
                    await self.db.insert_item("mainsail", "macros", new)
                if ndash != dash and ndash is not None:
                    await self.db.insert_item("mainsail", "dashboard", ndash)
                notes += n
            try:
                await self.db.delete_item(NS, "installed")
            except Exception:
                pass
            return notes

    async def status(self) -> List[str]:
        if self.db is None:
            return ["Moonraker's database is not available"]
        rec = fix_record(await self._get(NS, "installed"))
        return status_lines(await self._get("fluidd", "macros"),
                            await self._get("mainsail", "macros"), rec,
                            self.spec, self.left_out)

    async def _remote_ui(self, action: Any = "status") -> None:
        action = str(action or "status").strip().lower()
        try:
            if action == "apply":
                self.last_notes = []
                missing = await self.apply()
                lines = list(self.last_notes) or ["Nothing new to add"]
                lines += ["%s: no macro settings yet (open it once)"
                          % (ui.capitalize(),) for ui in missing]
                lines.append("Reload the Fluidd or Mainsail page to see it")
            elif action == "remove":
                lines = await self.remove()
                lines.append("Reload the Fluidd or Mainsail page; now "
                             "PLUGIN_DISABLE NAME=macro-pack if you mean to "
                             "switch the pack off (a Moonraker restart with "
                             "the pack on adds the groups again)")
            elif action == "status":
                lines = await self.status()
            else:
                lines = ["!! KILN_MACRO_PACK_UI: ACTION=status, apply or "
                         "remove"]
        except Exception as e:
            logging.exception("kiln_macro_pack: %s", action)
            lines = ["!! KILN_MACRO_PACK_UI: %s" % (e,)]
        for line in lines:
            if not line.startswith("!!"):
                line = "// " + line
            self.server.send_event("server:gcode_response", line)

    # Camera

    def _say(self, lines: List[str]) -> None:
        for line in lines:
            if not line.startswith("!!"):
                line = "// " + line
            self.server.send_event("server:gcode_response", line)

    async def _fetch(self, cam: int, path: str, timeout: float = 5.
                     ) -> Optional[bytes]:
        """GET PATH from camera CAM's ustreamer; None when it doesn't
        answer"""
        port = CAMERA_PORTS.get(cam)
        if port is None or self.http is None:
            return None
        try:
            resp = await self.http.get(
                "http://127.0.0.1:%d%s" % (port, path),
                connect_timeout=timeout, request_timeout=timeout,
                attempts=1, enable_cache=False)
        except Exception:
            return None
        if resp.has_error() or resp.status_code != 200:
            return None
        return resp.content

    async def _state(self, cam: int) -> Any:
        raw = await self._fetch(cam, "/state")
        try:
            return json.loads(raw) if raw else None
        except ValueError:
            return None

    def _snap_folder(self) -> pathlib.Path:
        fm = self.server.lookup_component("file_manager")
        return pathlib.Path(fm.get_directory("config")) / SNAP_DIR

    async def _light(self, white: Optional[float] = None
                     ) -> Optional[float]:
        """The chamber light's white now (None: no light); with WHITE,
        set it first"""
        kapis = self.server.lookup_component("klippy_apis")
        try:
            st = await kapis.query_objects({"led chamber_led": None})
            now = float(st["led chamber_led"]["color_data"][0][3])
        except Exception:
            return None
        if white is not None:
            await kapis.run_gcode("SET_LED LED=chamber_led WHITE=%.3f"
                                  % (white,))
        return now

    async def snapshot(self, cam: int, light: bool, tag: str = ""
                       ) -> List[str]:
        """Save camera CAM's picture; the console lines saying where"""
        async with self.snap_lock:
            before = None
            if light:
                before = await self._light(1.0)
                if before is None:
                    light = False
                elif before < 1.0:
                    await asyncio.sleep(LIGHT_SETTLE_S)
            try:
                jpeg = await self._fetch(cam, "/snapshot", timeout=10.)
            finally:
                if light and before is not None and before < 1.0:
                    try:
                        await self._light(before)
                    except Exception:
                        logging.exception("kiln_macro_pack: light back")
            if not jpeg or not jpeg.startswith(b"\xff\xd8"):
                return ["!! KILN_CAMERA_SNAPSHOT: camera %d gives no picture "
                        "(KILN_CAMERA_STATUS)" % (cam,)]
            folder = self._snap_folder()
            name = snap_name(time.time(), cam, tag)
            loop = asyncio.get_running_loop()

            def write() -> None:
                folder.mkdir(parents=True, exist_ok=True)
                tmp = folder / (".tmp-" + name)
                tmp.write_bytes(jpeg)
                os.replace(tmp, folder / name)
                prune_snapshots(folder)
            await loop.run_in_executor(None, write)
            logging.info("kiln_macro_pack: snapshot %s", name)
            return ["Snapshot saved: %s/%s (%d KB)" % (SNAP_DIR, name,
                                                      len(jpeg) // 1024)]

    async def camera_status(self) -> List[str]:
        lines = [camera_line(c, await self._state(c)) for c in CAMERA_PORTS]
        a = self.auto
        lines.append("Auto snapshots: %s%s" % (
            {"off": "off", "end": "when a print ends",
             "first_layer": "after the first layer",
             "both": "after the first layer and when a print ends"}
            [a["snap"]], ", with the light" if a["light"] and
            a["snap"] != "off" else ""))
        try:
            n = len([f for f in self._snap_folder().iterdir()
                     if SNAP_NAME.match(f.name)])
        except OSError:
            n = 0
        lines.append("Snapshots kept: %d of %d, in the config folder: %s/"
                     % (n, SNAP_KEEP, SNAP_DIR))
        return lines

    async def camera_service(self, action: str) -> List[str]:
        machine = self.server.lookup_component("machine", None)
        prov = machine.get_system_provider() if machine else None
        if type(prov).__name__ != "KilnAgentProvider":
            return ["!! KILN_CAMERA_%s: needs Kiln OS's camera service"
                    % (action.upper(),)]
        try:
            await prov.do_service_action(action, CAMERA_SERVICE)
        except Exception as e:
            return ["!! KILN_CAMERA_%s: %s" % (action.upper(), e)]
        if action == "stop":
            return ["Cameras off (until KILN_CAMERA_ON or the next start "
                    "of the printer)"]
        await asyncio.sleep(3.)
        return [camera_line(c, await self._state(c)) for c in CAMERA_PORTS]

    async def set_auto(self, snap: Any, light: Any) -> List[str]:
        a = dict(self.auto)
        if snap is not None:
            snap = str(snap).strip().lower()
            if snap not in CAMERA_AUTO:
                return ["!! KILN_CAMERA_AUTO: SNAP=off, end, first_layer or "
                        "both"]
            a["snap"] = snap
        if light is not None:
            a["light"] = str(light).strip() in ("1", "true", "yes", "on")
        self.auto = a
        if self.db is not None:
            await self.db.insert_item(NS, "camera_auto", a)
        return (await self.camera_status())[-2:-1]

    async def _remote_camera(self, action: Any = "status", camera: Any = 1,
                             light: Any = 0, snap: Any = None) -> None:
        action = str(action or "status").strip().lower()
        try:
            cam = int(camera)
        except (TypeError, ValueError):
            cam = 0
        try:
            if action == "status":
                lines = await self.camera_status()
            elif action == "snapshot":
                if cam not in CAMERA_PORTS:
                    lines = ["!! KILN_CAMERA_SNAPSHOT: CAMERA=1 or 2"]
                else:
                    lines = await self.snapshot(
                        cam, str(light).strip() in ("1", "true"))
            elif action in ("start", "stop", "restart"):
                lines = await self.camera_service(action)
            elif action == "auto":
                lines = await self.set_auto(snap, None if light in (None, "")
                                            else light)
            else:
                lines = ["!! kiln_macro_pack_camera: unknown action %s"
                         % (action,)]
        except Exception as e:
            logging.exception("kiln_macro_pack: camera %s", action)
            lines = ["!! KILN_CAMERA: %s" % (e,)]
        self._say(lines)

    async def _auto_snap(self, moment: str) -> None:
        """An automatic snapshot of camera 1 (a failure is a log line)"""
        try:
            lines = await self.snapshot(1, self.auto["light"],
                                        "%s-%s" % (self.job_name, moment))
            if lines and lines[0].startswith("!!"):
                logging.info("kiln_macro_pack: auto snapshot: %s", lines[0])
            else:
                self._say(lines)
        except Exception:
            logging.exception("kiln_macro_pack: auto snapshot")

    async def _on_job_state(self, event: Any, prev: Dict[str, Any],
                            new: Dict[str, Any]) -> None:
        ev = str(getattr(event, "name", event)).lower()
        if ev == "started":
            self.layer_done = False
            name = os.path.basename(str(new.get("filename") or ""))
            self.job_name = os.path.splitext(name)[0]
        elif ev in ("complete", "cancelled", "error") and \
                self.auto["snap"] in ("end", "both"):
            await self._auto_snap({"complete": "done"}.get(ev, ev))

    async def _on_layer(self, layer: Any, total: Any) -> None:
        if self.layer_done or self.auto["snap"] not in ("first_layer",
                                                         "both"):
            return
        try:
            if int(layer) < 2:
                return
        except (TypeError, ValueError):
            return
        self.layer_done = True
        await self._auto_snap("layer1")



def load_component(config: Any) -> MacroPack:
    return MacroPack(config)
