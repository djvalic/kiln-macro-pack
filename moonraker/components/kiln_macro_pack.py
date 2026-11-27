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
# This file may be distributed under the terms of the GNU GPLv3 license.
import asyncio
import copy
import json
import logging
import pathlib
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


def load_spec(path: pathlib.Path = SPEC) -> Dict[str, Any]:
    with open(path) as f:
        spec = json.load(f)
    if not isinstance(spec.get("groups"), list):
        raise ValueError("ui-groups.json: no groups")
    return spec


def new_record() -> Dict[str, Any]:
    return {"version": 1,
            "fluidd": {"categories": {}, "group_category": {}, "stored": {},
                       "offered": [], "offered_groups": []},
            "mainsail": {"groups": {}, "group_key": {}, "placed": {},
                         "offered": [], "offered_groups": []}}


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
                     "color": "", "categoryId": cid, "order": order}
            order += 1
            stored.append(entry)
            names.add(key)
            r["stored"][key] = {k: entry[k] for k in FLUIDD_FIELDS}
            added += 1
    notes = []
    if added_cats or added:
        notes.append("Fluidd: %d categories and %d macros added"
                     % (added_cats, added))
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
    return {"name": g["name"], "color": g.get("mainsail_color", "primary"),
            "colorCustom": "#fff", "showInStandby": True,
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
    notes = []
    if made or added:
        notes.append("Mainsail: %d groups and %d macros added"
                     % (made, added))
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
                 spec: Dict[str, Any]) -> List[str]:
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
    return lines


class MacroPack:
    def __init__(self, config: Any) -> None:
        self.server = config.get_server()
        self.lock = asyncio.Lock()
        self.retry_task: Optional[asyncio.Task] = None
        self.last_notes: List[str] = []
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

    async def component_init(self) -> None:
        # Never stops Moonraker: a failure is a log line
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

    async def apply(self) -> List[str]:
        """Merge what is still to offer; returns the interfaces that have
        no settings yet (looked at again later)."""
        if self.db is None:
            return []
        async with self.lock:
            rec = fix_record(await self._get(NS, "installed"))
            missing, notes = [], []
            fl = await self._get("fluidd", "macros")
            if fl is None:
                missing.append("fluidd")
            elif fluidd_shape_ok(fl):
                new, n = fluidd_apply(fl, rec, self.spec)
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
                new, n = mainsail_apply(ms, rec, self.spec)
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
                            self.spec)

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


def load_component(config: Any) -> MacroPack:
    return MacroPack(config)
