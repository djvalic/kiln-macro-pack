#!/usr/bin/env python3
"""moonraker/components/kiln_macro_pack.py with a stand-in Moonraker and
database: the pack's groups merged into Fluidd 1.38's and Mainsail 2.19's
macro settings (the shapes their own code keeps), never over yours, once;
removed again with what you changed kept.

Fluidd's start: what S66ad5x-fluidd-defaults writes from Kiln OS's
fluidd-macros.json (tests/fixtures, checked against a Kiln OS checkout when
KILN_TOOLS or KILN_OS names one).

usage: python3 tests/test_component.py
"""
import asyncio
import copy
import importlib.util
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
spec_ = importlib.util.spec_from_file_location("kiln_macro_pack", os.path.join(
    PLUGIN, "moonraker", "components", "kiln_macro_pack.py"))
K = importlib.util.module_from_spec(spec_)
spec_.loader.exec_module(K)
SPEC = K.load_spec()
FIXTURE = os.path.join(HERE, "fixtures", "fluidd-macros.json")


def fixture():
    with open(FIXTURE) as f:
        return json.load(f)


def s66_fluidd():
    """Fluidd's macros as S66ad5x-fluidd-defaults writes them (its code)"""
    spec = fixture()
    stored = []
    for cid, items in spec["groups"].items():
        for order, (name, alias, busy) in enumerate(items):
            stored.append({"name": name.lower(), "alias": alias,
                           "visible": True,
                           "disabledWhilePrinting": bool(busy), "color": "",
                           "categoryId": cid, "order": order})
    for name in spec["hidden"]:
        stored.append({"name": name.lower(), "alias": "", "visible": False,
                       "disabledWhilePrinting": False, "color": "",
                       "categoryId": "0", "order": None})
    return {"categories": spec["categories"], "stored": stored,
            "expanded": list(range(len(spec["categories"]) + 1))}


def s66_mainsail():
    spec = fixture()
    return {"mode": "simple", "macrogroups": {},
            "hiddenMacros": [n.upper() for n in spec["hidden"]]}


# Mainsail 2.19's own new group and new macro entry (its store's
# addGroup / addMacroToMacrogroup): the keys it keeps
MAINSAIL_GROUP_KEYS = {"name", "color", "colorCustom", "showInStandby",
                       "showInPause", "showInPrinting", "macros"}
MAINSAIL_MACRO_KEYS = {"pos", "name", "color", "showInStandby",
                       "showInPrinting", "showInPause"}
# Fluidd 1.38's entry defaults (Oa) and name: what ja() keeps
FLUIDD_ENTRY_KEYS = {"name", "alias", "visible", "disabledWhilePrinting",
                     "color", "categoryId", "order"}


def ids():
    n = iter(range(1000))
    return lambda: "id-%d" % next(n)


def by_name(cur):
    return {e["name"]: e for e in cur["stored"]}


class Fluidd(unittest.TestCase):
    def apply(self, cur, rec=None, spec=SPEC):
        rec = rec if rec is not None else K.new_record()
        new, notes = K.fluidd_apply(cur, rec, spec)
        return new, rec, notes

    def test_fixture_is_kilns(self):
        kiln = os.environ.get("KILN_OS") or (
            os.environ.get("KILN_TOOLS") and os.path.dirname(
                os.path.abspath(os.environ["KILN_TOOLS"])))
        if not kiln:
            self.skipTest("no Kiln OS checkout")
        path = os.path.join(kiln, "buildroot/board/ad5x/rootfs-overlay/usr/"
                            "share/ad5x/fluidd-macros.json")
        with open(path) as a, open(FIXTURE) as b:
            self.assertEqual(json.load(a), json.load(b))

    def test_kiln_default(self):
        cur = s66_fluidd()
        new, rec, notes = self.apply(cur)
        old = by_name(cur)
        got = by_name(new)
        # Kiln's entries and categories untouched
        for name, e in old.items():
            self.assertEqual(got[name], e, name)
        self.assertEqual(new["categories"][:len(cur["categories"])],
                         cur["categories"])
        # Own categories only where Kiln has none of that kind
        own = [c for c in new["categories"]
               if c["id"].startswith("kiln-macro-pack-")]
        self.assertEqual([c["id"] for c in own],
                         ["kiln-macro-pack-heat", "kiln-macro-pack-motion",
                          "kiln-macro-pack-maintenance"])
        self.assertEqual(new["expanded"][-3:], [6, 7, 8])
        # Pack macros into Kiln's categories, after Kiln's own
        self.assertEqual(got["kiln_light"]["categoryId"], "ad5x-light")
        self.assertEqual(got["kiln_light"]["order"], 4)
        self.assertEqual(got["kiln_ifs_load"]["categoryId"], "ad5x-ifs")
        self.assertTrue(got["kiln_ifs_load"]["disabledWhilePrinting"])
        self.assertFalse(got["kiln_ifs_stop"]["disabledWhilePrinting"])
        self.assertEqual(got["kiln_ifs_load"]["alias"], "Load slot")
        # An existing Kiln macro without a place gets one
        self.assertEqual(got["heater_idle_timeout"]["categoryId"],
                         "kiln-macro-pack-heat")
        # ... one placed by Kiln stays where it is
        self.assertEqual(got["load_filament"], old["load_filament"])
        self.assertEqual(got["ifs_tune_run"]["categoryId"], "ad5x-system")
        for e in new["stored"]:
            self.assertEqual(set(e), FLUIDD_ENTRY_KEYS)
        self.assertTrue(notes)

    def test_second_start_changes_nothing(self):
        new, rec, _ = self.apply(s66_fluidd())
        again, rec2, notes = self.apply(new, copy.deepcopy(rec))
        self.assertEqual(again, new)
        self.assertEqual(notes, [])

    def test_your_deletions_stay_and_new_version_adds(self):
        new, rec, _ = self.apply(s66_fluidd())
        # You delete the pack's Heat category and its light entry
        new["categories"] = [c for c in new["categories"]
                             if c["id"] != "kiln-macro-pack-heat"]
        new["stored"] = [e for e in new["stored"]
                         if e["name"] not in ("kiln_light",)]
        spec2 = copy.deepcopy(SPEC)
        spec2["groups"][0]["macros"].append(
            {"macro": "KILN_NEW", "label": "New", "idle_only": False})
        heat = next(g for g in spec2["groups"] if g["id"] == "heat")
        heat["macros"].append({"macro": "KILN_HOT", "label": "Hot",
                               "idle_only": True})
        v2, rec, notes = self.apply(new, rec, spec2)
        got = by_name(v2)
        self.assertNotIn("kiln_light", got)
        self.assertNotIn("kiln-macro-pack-heat",
                         [c["id"] for c in v2["categories"]])
        self.assertEqual(got["kiln_new"]["categoryId"], "ad5x-light")
        self.assertNotIn("kiln_hot", got)   # its category is gone
        self.assertEqual(notes, ["Fluidd: 0 categories and 1 macros added"])

    def test_your_own_categories_only(self):
        cur = {"categories": [{"id": "mine", "name": "My macros"}],
               "stored": [{"name": "kiln_park", "alias": "Park!",
                           "visible": True, "disabledWhilePrinting": False,
                           "color": "", "categoryId": "mine", "order": 0}],
               "expanded": [0, 1]}
        new, rec, _ = self.apply(cur)
        self.assertEqual(new["categories"][0], cur["categories"][0])
        self.assertEqual(len(new["categories"]), 1 + len(SPEC["groups"]))
        self.assertEqual(by_name(new)["kiln_park"], cur["stored"][0])

    def test_shape(self):
        self.assertTrue(K.fluidd_shape_ok(s66_fluidd()))
        self.assertTrue(K.fluidd_shape_ok({}))
        for bad in (None, [], {"categories": ["old", "style"]},
                    {"stored": {}}, {"stored": [{"alias": "x"}]}):
            self.assertFalse(K.fluidd_shape_ok(bad), bad)

    def test_remove_keeps_what_you_changed(self):
        kiln = s66_fluidd()
        new, rec, _ = self.apply(kiln)
        cats = {c["id"]: c for c in new["categories"]}
        cats["kiln-macro-pack-maintenance"]["name"] = "Upkeep"   # renamed
        got = by_name(new)
        got["kiln_ifs_slot"]["alias"] = "Slot"                    # edited
        got["kiln_light"]["order"] = 0                            # dragged
        new["stored"].append({"name": "my_macro", "alias": "",
                              "visible": True,
                              "disabledWhilePrinting": False, "color": "",
                              "categoryId": "kiln-macro-pack-heat",
                              "order": 9})                       # yours
        out, notes = K.fluidd_remove(new, rec)
        left = by_name(out)
        ids_left = [c["id"] for c in out["categories"]]
        self.assertIn("kiln-macro-pack-maintenance", ids_left)
        self.assertIn("kiln-macro-pack-heat", ids_left)
        self.assertNotIn("kiln-macro-pack-motion", ids_left)
        self.assertIn("kiln_ifs_slot", left)
        self.assertNotIn("kiln_park", left)
        self.assertNotIn("kiln_light", left)   # order doesn't count
        self.assertIn("my_macro", left)
        self.assertNotIn("kiln_ifs_load", left)
        # Kiln's own entries and categories as before
        for name, e in by_name(kiln).items():
            self.assertEqual(left[name], e)
        for c in kiln["categories"]:
            self.assertIn(c, out["categories"])
        self.assertEqual(out["expanded"], list(range(len(ids_left) + 1)))
        self.assertIn("Fluidd: kept what you changed: 2 categories, "
                      "1 macros", notes)

    def test_remove_all_untouched(self):
        kiln = s66_fluidd()
        new, rec, _ = self.apply(kiln)
        out, _ = K.fluidd_remove(new, rec)
        self.assertEqual(out["stored"], kiln["stored"])
        self.assertEqual(out["categories"], kiln["categories"])


class Mainsail(unittest.TestCase):
    def apply(self, cur, rec=None, spec=SPEC):
        rec = rec if rec is not None else K.new_record()
        new, notes = K.mainsail_apply(cur, rec, spec, new_id=ids())
        return new, rec, notes

    def test_kiln_default_mode_kept(self):
        cur = s66_mainsail()
        new, rec, notes = self.apply(cur)
        self.assertEqual(new["mode"], "simple")
        self.assertEqual(new["hiddenMacros"], cur["hiddenMacros"])
        groups = new["macrogroups"]
        self.assertEqual(len(groups), len(SPEC["groups"]))
        for g in groups.values():
            self.assertEqual(set(g), MAINSAIL_GROUP_KEYS)
            for m in g["macros"]:
                self.assertEqual(set(m), MAINSAIL_MACRO_KEYS)
            self.assertEqual([m["pos"] for m in g["macros"]],
                             list(range(1, len(g["macros"]) + 1)))
        ifs = next(g for g in groups.values() if g["name"] == "IFS")
        load = next(m for m in ifs["macros"] if m["name"] == "KILN_IFS_LOAD")
        stop = next(m for m in ifs["macros"] if m["name"] == "KILN_IFS_STOP")
        self.assertFalse(load["showInPrinting"] or load["showInPause"])
        self.assertTrue(stop["showInPrinting"] and stop["showInPause"])
        self.assertEqual(ifs["color"], "info")
        self.assertEqual(notes, ["Mainsail: %d groups and 0 more macros "
                                 "added" % len(SPEC["groups"])])

    def test_your_groups_and_mode_kept(self):
        mine = {"name": "ifs", "color": "primary", "colorCustom": "#fff",
                "showInStandby": True, "showInPause": True,
                "showInPrinting": True,
                "macros": [{"pos": 1, "name": "T0", "color": "group",
                            "showInStandby": True, "showInPrinting": True,
                            "showInPause": True}]}
        cur = {"mode": "expert", "hiddenMacros": ["FOO"],
               "macrogroups": {"u1": mine}}
        new, rec, notes = self.apply(cur)
        self.assertEqual(new["mode"], "expert")
        self.assertEqual(new["macrogroups"]["u1"], mine)
        names = [g["name"] for g in new["macrogroups"].values()]
        self.assertEqual(names.count("ifs") + names.count("IFS"), 1)
        self.assertIn("Mainsail: you have groups named IFS already: left as "
                      "they are", notes)

    def test_second_start_and_new_version(self):
        new, rec, _ = self.apply(s66_mainsail())
        again, rec, notes = self.apply(new, rec)
        self.assertEqual(again, new)
        self.assertEqual(notes, [])
        spec2 = copy.deepcopy(SPEC)
        spec2["groups"][0]["macros"].append(
            {"macro": "KILN_NEW", "label": "New", "idle_only": True})
        v2, rec, notes = self.apply(again, rec, spec2)
        light = next(g for g in v2["macrogroups"].values()
                     if g["name"] == "Light & sound")
        self.assertEqual(light["macros"][-1]["name"], "KILN_NEW")
        self.assertEqual(light["macros"][-1]["pos"], len(light["macros"]))
        # Still the pack's: remove takes it out with the new macro
        out, _, _ = K.mainsail_remove(v2, None, rec)
        self.assertEqual(out["macrogroups"], {})

    def test_deleted_group_stays_deleted(self):
        new, rec, _ = self.apply(s66_mainsail())
        gone = next(k for k, g in new["macrogroups"].items()
                    if g["name"] == "Move & park")
        del new["macrogroups"][gone]
        again, rec, _ = self.apply(new, rec)
        self.assertNotIn("Move & park",
                         [g["name"] for g in again["macrogroups"].values()])

    def test_remove_keeps_changed_and_dashboard(self):
        new, rec, _ = self.apply(s66_mainsail())
        new["macrogroups"]["mine"] = {"name": "Mine", "macros": []}
        heat = next(k for k, g in new["macrogroups"].items()
                    if g["name"] == "Heat & cool")
        new["macrogroups"][heat]["color"] = "success"            # changed
        some = next(k for k in rec["mainsail"]["groups"] if k != heat)
        dash = {"desktopLayout1": [{"name": "macrogroup_" + some,
                                    "visible": True},
                                   {"name": "macrogroup_mine",
                                    "visible": True},
                                   {"name": "webcam", "visible": True}],
                "mobileLayout": [{"name": "macrogroup_" + heat,
                                  "visible": True}],
                "other": 1}
        out, ndash, notes = K.mainsail_remove(new, dash, rec)
        self.assertEqual(sorted(out["macrogroups"]), sorted(["mine", heat]))
        self.assertEqual(ndash["desktopLayout1"],
                         dash["desktopLayout1"][1:])
        self.assertEqual(ndash["mobileLayout"], dash["mobileLayout"])
        self.assertEqual(ndash["other"], 1)
        self.assertIn("Mainsail: kept 1 groups you changed", notes)
        self.assertEqual(out["mode"], "simple")

    def test_shape(self):
        self.assertTrue(K.mainsail_shape_ok(s66_mainsail()))
        for bad in (None, [], {"macrogroups": []},
                    {"macrogroups": {"x": "y"}},
                    {"macrogroups": {"x": {"macros": {}}}}):
            self.assertFalse(K.mainsail_shape_ok(bad), bad)


# The component in a stand-in Moonraker

class FakeDB:
    def __init__(self, data):
        self.data = data            # {namespace: {key: value}}
        self.writes = []
        self.local = []

    def register_local_namespace(self, ns, forbidden=False, parse_keys=False):
        self.local.append(ns)

    async def get_item(self, ns, key, default=None):
        return copy.deepcopy(self.data.get(ns, {}).get(key, default))

    async def insert_item(self, ns, key, value):
        self.writes.append((ns, key))
        self.data.setdefault(ns, {})[key] = copy.deepcopy(value)

    async def delete_item(self, ns, key):
        self.writes.append((ns, "-" + key))
        return self.data.get(ns, {}).pop(key)


class FakeServer:
    def __init__(self, db):
        self.db = db
        self.remote = {}
        self.events = []

    def lookup_component(self, name, default=None):
        return self.db if name == "database" else default

    def register_remote_method(self, name, cb):
        self.remote[name] = cb

    def send_event(self, event, *args):
        self.events.append((event,) + args)


class Config:
    def __init__(self, server):
        self.server = server

    def get_server(self):
        return self.server


def run(coro):
    return asyncio.run(coro)


class Component(unittest.TestCase):
    def make(self, data):
        db = FakeDB(data)
        srv = FakeServer(db)
        comp = K.load_component(Config(srv))
        return comp, srv, db

    def console(self, srv):
        out = [a[0] for e, *a in srv.events if e == "server:gcode_response"]
        srv.events.clear()
        return out

    def test_start_applies_once(self):
        comp, srv, db = self.make({"fluidd": {"macros": s66_fluidd()},
                                   "mainsail": {"macros": s66_mainsail()}})
        self.assertEqual(db.local, ["kiln_macro_pack"])
        self.assertIn("kiln_macro_pack_ui", srv.remote)
        run(comp.component_init())
        self.assertIsNone(comp.retry_task)
        self.assertIn(("fluidd", "macros"), db.writes)
        self.assertIn(("mainsail", "macros"), db.writes)
        first = copy.deepcopy(db.data)
        db.writes.clear()
        run(comp.component_init())       # the next Moonraker start
        self.assertEqual(db.data, first)
        self.assertEqual(db.writes, [("kiln_macro_pack", "installed")])

    def test_no_settings_yet(self):
        comp, srv, db = self.make({"fluidd": {"macros": s66_fluidd()}})
        missing = run(comp.apply())
        self.assertEqual(missing, ["mainsail"])
        self.assertNotIn("mainsail", db.data)

    def test_other_shape_left_alone(self):
        odd = {"categories": ["old"], "stored": []}
        comp, srv, db = self.make({"fluidd": {"macros": odd},
                                   "mainsail": {"macros": s66_mainsail()}})
        run(comp.apply())
        self.assertEqual(db.data["fluidd"]["macros"], odd)
        run(srv.remote["kiln_macro_pack_ui"](action="status"))
        out = self.console(srv)
        self.assertTrue(any("not as Fluidd 1.38 keeps them" in l
                            for l in out), out)

    def test_console_actions(self):
        kiln_f, kiln_m = s66_fluidd(), s66_mainsail()
        comp, srv, db = self.make({"fluidd": {"macros": kiln_f},
                                   "mainsail": {"macros": kiln_m}})
        cb = srv.remote["kiln_macro_pack_ui"]
        run(cb(action="status"))
        out = self.console(srv)
        self.assertIn("// Nothing applied yet: KILN_MACRO_PACK_UI "
                      "ACTION=apply", out)
        run(cb(action="apply"))
        out = self.console(srv)
        self.assertTrue(out[0].startswith("// Fluidd: 3 categories and "), out)
        run(cb(action="status"))
        out = self.console(srv)
        self.assertTrue(any(l.startswith("// Mainsail is in simple mode")
                            for l in out), out)
        run(cb(action="remove"))
        out = self.console(srv)
        self.assertEqual(db.data["fluidd"]["macros"]["stored"],
                         kiln_f["stored"])
        self.assertEqual(db.data["mainsail"]["macros"], kiln_m)
        self.assertNotIn("installed", db.data["kiln_macro_pack"])
        self.assertTrue(all(l.startswith("//") for l in out), out)
        run(cb(action="nonsense"))
        self.assertTrue(self.console(srv)[0].startswith("!! "))

    def test_errors_never_stop_moonraker(self):
        comp, srv, db = self.make({})

        async def boom(*a, **k):
            raise RuntimeError("database gone")
        db.get_item = boom
        run(comp.component_init())       # logs, doesn't raise
        run(srv.remote["kiln_macro_pack_ui"](action="apply"))
        self.assertTrue(self.console(srv)[0].startswith(
            "!! KILN_MACRO_PACK_UI: database gone"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
