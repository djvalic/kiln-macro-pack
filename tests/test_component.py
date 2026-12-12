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
import pathlib
import tempfile
import time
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
    """What Kiln OS up to v1.0.1 wrote: simple mode, no groups"""
    spec = fixture()
    return {"mode": "simple", "macrogroups": {},
            "hiddenMacros": [n.upper() for n in spec["hidden"]]}


def s66_mainsail_groups():
    """What Kiln OS from v1.0.2 writes: Fluidd's categories as Mainsail
    groups with the same ids, plus Uncategorized"""
    spec = fixture()
    def group(name, items):
        return {"name": name, "color": "primary", "showInStandby": True,
                "showInPrinting": True, "showInPause": True,
                "macros": [{"pos": i + 1, "name": n.upper(), "color": "group",
                            "showInStandby": True, "showInPrinting": not b,
                            "showInPause": not b}
                           for i, (n, _, b) in enumerate(items)]}
    groups = {c["id"]: group(c["name"], spec["groups"].get(c["id"], []))
              for c in spec["categories"]}
    # At a start before the pack: macros in no group, the pack's among them
    groups["ad5x-other"] = group("Uncategorized", [
        ("KILN_WEBUI", "", 0), ("HEATER_IDLE_TIMEOUT", "", 0),
        ("KILN_PARK", "", 0), ("ZCONTROL_ON", "", 0)])
    return {"mode": "expert", "macrogroups": groups,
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
                          "kiln-macro-pack-maintenance",
                          "kiln-macro-pack-plugins",
                          "kiln-macro-pack-camera",
                          "kiln-macro-pack-test"])
        self.assertEqual(new["expanded"][-6:], [6, 7, 8, 9, 10, 11])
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
        new, notes = K.mainsail_apply(cur, rec, spec)
        return new, rec, notes

    def where(self, cur):
        """macro -> group key, failing on a macro in two groups"""
        out = {}
        for k, g in cur["macrogroups"].items():
            for m in g["macros"]:
                self.assertNotIn(m["name"], out, m["name"])
                out[m["name"]] = k
        return out

    def test_same_as_fluidd(self):
        """Each macro in the Mainsail group with the id of its Fluidd
        category, after both applied to Kiln OS's defaults"""
        fl, frec = s66_fluidd(), K.new_record()
        fl, _ = K.fluidd_apply(fl, frec, SPEC)
        ms, rec, notes = self.apply(s66_mainsail_groups(), frec)
        fcat = {e["name"].upper(): e["categoryId"] for e in fl["stored"]
                if e["visible"] and e["categoryId"] != "0"}
        placed = {m: k for m, k in self.where(ms).items()
                  if k != "ad5x-other"}
        self.assertEqual(placed, fcat)
        self.assertEqual(
            [m["name"] for m in ms["macrogroups"]["ad5x-other"]["macros"]],
            ["ZCONTROL_ON"])
        self.assertEqual(
            [m["pos"] for m in ms["macrogroups"]["ad5x-other"]["macros"]],
            [1])
        self.assertEqual(
            {k: g["name"] for k, g in ms["macrogroups"].items()
             if k != "ad5x-other"},
            {c["id"]: c["name"] for c in fl["categories"]})

    def test_kiln_groups_reused(self):
        kiln = s66_mainsail_groups()
        new, rec, notes = self.apply(kiln)
        self.assertEqual(new["mode"], "expert")
        self.assertEqual(new["hiddenMacros"], kiln["hiddenMacros"])
        groups = new["macrogroups"]
        own = sorted(k for k in groups if k not in kiln["macrogroups"])
        self.assertTrue(own and all(k.startswith(K.OWN_CATEGORY)
                                    for k in own), own)
        for g in groups.values():
            self.assertEqual(set(g) - {"colorCustom"},
                             MAINSAIL_GROUP_KEYS - {"colorCustom"})
            for m in g["macros"]:
                self.assertEqual(set(m), MAINSAIL_MACRO_KEYS)
            self.assertEqual([m["pos"] for m in g["macros"]],
                             list(range(1, len(g["macros"]) + 1)))
        ifs = groups["ad5x-ifs"]
        load = next(m for m in ifs["macros"] if m["name"] == "KILN_IFS_LOAD")
        stop = next(m for m in ifs["macros"] if m["name"] == "KILN_IFS_STOP")
        self.assertFalse(load["showInPrinting"] or load["showInPause"])
        self.assertTrue(stop["showInPrinting"] and stop["showInPause"])
        # Kiln's own entries first, unchanged
        n = len(kiln["macrogroups"]["ad5x-ifs"]["macros"])
        self.assertEqual(ifs["macros"][:n],
                         kiln["macrogroups"]["ad5x-ifs"]["macros"])
        self.where(new)

    def test_older_kiln_own_groups(self):
        cur = s66_mainsail()
        new, rec, notes = self.apply(cur)
        self.assertEqual(new["mode"], "simple")
        self.assertTrue(all(k.startswith(K.OWN_CATEGORY)
                            for k in new["macrogroups"]))
        self.assertEqual(
            sorted(g["name"] for g in new["macrogroups"].values()),
            sorted(g["name"] for g in SPEC["groups"]))
        self.where(new)
        self.assertNotIn("SET_GCODE_OFFSET", self.where(new))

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
        for kiln in (s66_mainsail(), s66_mainsail_groups()):
            new, rec, _ = self.apply(kiln)
            again, rec, notes = self.apply(new, rec)
            self.assertEqual(again, new)
            self.assertEqual(notes, [])
            spec2 = copy.deepcopy(SPEC)
            spec2["groups"][0]["macros"].append(
                {"macro": "KILN_NEW", "label": "New", "idle_only": True})
            v2, rec, notes = self.apply(again, rec, spec2)
            light = v2["macrogroups"][rec["mainsail"]["group_key"]["light"]]
            self.assertEqual(light["macros"][-1]["name"], "KILN_NEW")
            self.assertEqual(light["macros"][-1]["pos"], len(light["macros"]))
            # Remove takes out all the pack wrote, the new macro too (what
            # it moved out of Uncategorized goes back there at Kiln OS's
            # next start)
            out, _, _ = K.mainsail_remove(v2, None, rec)
            out["macrogroups"].pop("ad5x-other", None)
            want = dict(kiln["macrogroups"])
            want.pop("ad5x-other", None)
            self.assertEqual(out["macrogroups"], want)

    def test_deleted_group_stays_deleted(self):
        new, rec, _ = self.apply(s66_mainsail_groups())
        gone = K.OWN_CATEGORY + "motion"
        del new["macrogroups"][gone]
        again, rec, _ = self.apply(new, rec)
        self.assertNotIn(gone, again["macrogroups"])

    def test_remove_keeps_changed_and_dashboard(self):
        kiln = s66_mainsail_groups()
        new, rec, _ = self.apply(kiln)
        new["macrogroups"]["mine"] = {"name": "Mine", "macros": []}
        heat = K.OWN_CATEGORY + "heat"
        new["macrogroups"][heat]["color"] = "success"            # changed
        light = new["macrogroups"]["ad5x-light"]["macros"]
        moved = next(m for m in light if m["name"] == "KILN_SOUND")
        moved["color"] = "error"                                 # changed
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
        self.assertEqual(sorted(out["macrogroups"]),
                         sorted(list(kiln["macrogroups"]) + ["mine", heat]))
        left = out["macrogroups"]["ad5x-light"]["macros"]
        self.assertEqual([m["name"] for m in left],
                         [m["name"] for m in
                          kiln["macrogroups"]["ad5x-light"]["macros"]]
                         + ["KILN_SOUND"])
        self.assertEqual([m["pos"] for m in left],
                         list(range(1, len(left) + 1)))
        self.assertEqual(ndash["desktopLayout1"],
                         dash["desktopLayout1"][1:])
        self.assertEqual(ndash["mobileLayout"], dash["mobileLayout"])
        self.assertEqual(ndash["other"], 1)
        self.assertIn("Mainsail: kept what you changed: 1 groups, 1 macros",
                      notes)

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


class Colours(unittest.TestCase):
    def test_new_install_coloured(self):
        fl, rec = s66_fluidd(), K.new_record()
        fl, _ = K.fluidd_apply(fl, rec, SPEC)
        e = {x["name"]: x for x in fl["stored"]}
        self.assertEqual(e["kiln_preheat"]["color"], "#F57C00")
        self.assertEqual(e["kiln_camera_snapshot"]["color"], "#3949AB")
        self.assertEqual(e["kiln_light"]["color"], "#FFA000")
        ms, _ = K.mainsail_apply(s66_mainsail_groups(), rec, SPEC)
        heat = ms["macrogroups"][K.OWN_CATEGORY + "heat"]
        self.assertEqual((heat["color"], heat["colorCustom"]),
                         ("custom", "#F57C00"))
        self.assertTrue(rec["fluidd"]["colored"] and rec["mainsail"]["colored"])

    def colourless(self):
        """What pack 1.1 wrote: no colours, record without 'colored'"""
        spec = copy.deepcopy(SPEC)
        for g in spec["groups"]:
            g.pop("color")
        rec = K.new_record()
        fl, _ = K.fluidd_apply(s66_fluidd(), rec, spec)
        ms, _ = K.mainsail_apply(s66_mainsail_groups(), rec, spec)
        for ui in ("fluidd", "mainsail"):
            del rec[ui]["colored"]
        return fl, ms, K.fix_record(json.loads(json.dumps(rec)))

    def test_update_colours_once_keeps_yours(self):
        fl, ms, rec = self.colourless()
        mine = next(x for x in fl["stored"] if x["name"] == "kiln_park")
        mine["color"] = "#123456"                       # you chose one
        heat = ms["macrogroups"][K.OWN_CATEGORY + "heat"]
        heat["name"] = "Heat"                           # you changed it
        fl2, notes = K.fluidd_apply(fl, rec, SPEC)
        e = {x["name"]: x for x in fl2["stored"]}
        self.assertEqual(e["kiln_preheat"]["color"], "#F57C00")
        self.assertEqual(e["kiln_park"]["color"], "#123456")
        self.assertTrue(any("coloured" in n for n in notes), notes)
        ms2, notes = K.mainsail_apply(ms, rec, SPEC)
        self.assertEqual(ms2["macrogroups"][K.OWN_CATEGORY + "heat"]["color"],
                         heat["color"])
        cam = ms2["macrogroups"][K.OWN_CATEGORY + "camera"]
        self.assertEqual(cam["colorCustom"], "#3949AB")
        # Remove still recognises the recoloured entries as the pack's
        out, _ = K.fluidd_remove(copy.deepcopy(fl2), rec)
        self.assertNotIn("kiln_preheat", {x["name"] for x in out["stored"]})
        # Once only: a colour you take off later stays off
        e["kiln_preheat"]["color"] = ""
        fl3, _ = K.fluidd_apply(fl2, rec, SPEC)
        self.assertEqual({x["name"]: x for x in fl3["stored"]}
                         ["kiln_preheat"]["color"], "")


class CameraParts(unittest.TestCase):
    def test_snap_name(self):
        t = time.mktime((2026, 11, 27, 9, 5, 7, 0, 0, -1))
        self.assertEqual(K.snap_name(t, 1), "20261127-090507-cam1.jpg")
        name = K.snap_name(t, 2, "Benchy v2 (PLA)/x-done")
        self.assertEqual(name, "20261127-090507-Benchy_v2_PLA_x-done-cam2.jpg")
        self.assertTrue(K.SNAP_NAME.match(name))
        self.assertTrue(K.SNAP_NAME.match(K.snap_name(t, 1, "../..//")))
        self.assertLessEqual(len(K.snap_name(t, 1, "a" * 500)), 90)

    def test_prune_keeps_newest_and_others(self):
        with tempfile.TemporaryDirectory() as d:
            folder = pathlib.Path(d)
            names = ["202611%02d-120000-cam1.jpg" % i for i in range(1, 8)]
            for n in names + ["mine.jpg", "printer.cfg"]:
                (folder / n).write_bytes(b"x")
            gone = K.prune_snapshots(folder, keep=3)
            self.assertEqual(gone, names[:4])
            self.assertEqual(sorted(p.name for p in folder.iterdir()),
                             sorted(names[4:] + ["mine.jpg", "printer.cfg"]))
            self.assertEqual(K.prune_snapshots(folder / "none"), [])

    def test_camera_line(self):
        st = {"ok": True, "result": {
            "source": {"resolution": {"width": 1280, "height": 720},
                       "online": True, "desired_fps": 15,
                       "captured_fps": 30},
            "stream": {"clients": 1}}}
        self.assertEqual(K.camera_line(1, st),
                         "Camera 1: on, 1280x720, 15 fps set, 30 fps from "
                         "the camera, 1 watching")
        self.assertEqual(K.camera_line(2, None), "Camera 2: not running")
        st["result"]["source"]["online"] = False
        self.assertIn("no picture", K.camera_line(1, st))

    def test_camera_auto(self):
        self.assertEqual(K.camera_auto(None), {"snap": "off", "light": False})
        self.assertEqual(K.camera_auto({"snap": "both", "light": 1}),
                         {"snap": "both", "light": True})
        self.assertEqual(K.camera_auto({"snap": "always"})["snap"], "off")


class FakeTransport:
    """Moonraker's internal_transport with kiln_os's info endpoint"""
    def __init__(self, info):
        self.info = info
        self.calls = []

    async def call_method(self, method, request_arguments=None, **kw):
        self.calls.append(method)
        if isinstance(self.info, Exception):
            raise self.info
        return copy.deepcopy(self.info)


class FakeServer:
    def __init__(self, db, info=None):
        self.db = db
        self.remote = {}
        self.events = []
        self.transport = FakeTransport(info) if info is not None else None

    def lookup_component(self, name, default=None):
        if name == "internal_transport" and self.transport is not None:
            return self.transport
        return self.db if name == "database" else default

    def register_remote_method(self, name, cb):
        self.remote[name] = cb

    def register_event_handler(self, event, cb):
        self.handlers = getattr(self, "handlers", {})
        self.handlers[event] = cb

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
    def make(self, data, info=None):
        db = FakeDB(data)
        srv = FakeServer(db, info)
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
        self.assertTrue(out[0].startswith("// Fluidd: 6 categories and "), out)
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


# Which macros a printer gets (needs, filter_spec)

with open(os.path.join(HERE, "fixtures", "kiln-os-info-ad5x.json")) as f:
    AD5X_INFO = json.load(f)["1.22"]


def other_info(**feats):
    """kiln_os info of a printer that isn't the AD5X: no IFS, no soak, no
    setup wizard, no chamber light or camera; FEATS changes device
    features, a value "pending" one the printer hasn't found yet"""
    dev = dict(AD5X_INFO["device"], id="other", compatible=["x,y"])
    f = dict(dev["features"], **{"light.chamber": False, "camera": False,
                                 "filament.ifs": False})
    pending = []
    for k, v in feats.items():
        k = k.replace("_", ".")
        if v == "pending":
            f[k] = False
            pending.append(k)
        else:
            f[k] = v
    dev.update(features=f, pending=pending)
    return {"os_version": "v1.3.0", "api_version": "1.22",
            "features": ["plugins", "3mf_upload", "print_error", "webui"],
            "device": dev}


def macros_of(spec):
    return [m["macro"] for g in spec["groups"] for m in g["macros"]]


class Needs(unittest.TestCase):
    def test_every_need_is_a_known_name(self):
        """needs: kiln_os names (docs/api.md) or device names
        (docs/devices.md), each true on every AD5X image with device
        features"""
        for g in SPEC["groups"]:
            for m in g["macros"]:
                for n in m.get("needs", []):
                    with self.subTest(macro=m["macro"], need=n):
                        if n in K.OS_FEATURES:
                            # in kiln_os's list since v1.0.1 (plugin API
                            # 1.12, the pack's oldest)
                            self.assertIn(n, ("ifs", "soak", "setup_wizard",
                                              "plugins", "webui"))
                        else:
                            self.assertIs(
                                AD5X_INFO["device"]["features"].get(n),
                                True)

    def test_other_printer(self):
        spec, left = K.filter_spec(SPEC, other_info())
        got = macros_of(spec)
        for gone in ("KILN_LIGHT", "LED_ON", "KILN_BED_SOAK", "KILN_IFS_LOAD",
                     "T0", "IFS_TUNE_RUN", "KILN_PID_TUNE", "SETUP_WIZARD",
                     "KILN_CAMERA_SNAPSHOT"):
            self.assertNotIn(gone, got)
        for kept in ("KILN_PREHEAT", "KILN_PURGE", "KILN_PARK",
                     "KILN_PLUGINS", "KILN_WEBUI", "KILN_SOUND",
                     "KILN_HOST"):
            self.assertIn(kept, got)
        ids = [g["id"] for g in spec["groups"]]
        self.assertNotIn("ifs", ids)            # every macro left out
        self.assertNotIn("camera", ids)
        self.assertIn("light", ids)             # KILN_SOUND is still there
        self.assertIn("KILN_LIGHT (needs light.chamber)", left["hidden"])
        self.assertIn("KILN_SHAPER_TUNE (needs setup_wizard)",
                      left["hidden"])
        self.assertEqual(left["waiting"], [])
        # SPEC itself unchanged
        self.assertIn("KILN_LIGHT", macros_of(SPEC))

    def test_pending_and_unknown(self):
        spec, left = K.filter_spec(SPEC, other_info(camera="pending"))
        self.assertIn("KILN_CAMERA_STATUS (needs camera)", left["waiting"])
        self.assertNotIn("KILN_CAMERA_STATUS", macros_of(spec))
        # A name this image's registry doesn't list: there
        info = other_info()
        del info["device"]["features"]["light.chamber"]
        self.assertIn("KILN_LIGHT", macros_of(K.filter_spec(SPEC, info)[0]))
        # No device object, or no info: all
        for info in ({"features": ["ifs", "soak", "setup_wizard",
                                   "plugins", "webui"]}, None, "x", {}):
            self.assertEqual(K.filter_spec(SPEC, info)[0]["groups"],
                             SPEC["groups"])

    def test_left_out_comes_later(self):
        """A macro left out isn't recorded as offered: once the printer
        has what it needs, the next start adds it"""
        cur = s66_fluidd()
        rec = K.new_record()
        spec, _ = K.filter_spec(SPEC, other_info())
        first, _ = K.fluidd_apply(cur, rec, spec)
        self.assertNotIn("kiln_light", by_name(first))
        self.assertNotIn("kiln_light", rec["fluidd"]["offered"])
        self.assertNotIn("camera", rec["fluidd"]["offered_groups"])
        spec, _ = K.filter_spec(SPEC, other_info(
            light_chamber=True, camera=True))
        second, notes = K.fluidd_apply(first, rec, spec)
        self.assertEqual(by_name(second)["kiln_light"]["categoryId"],
                         "ad5x-light")
        self.assertIn("kiln-macro-pack-camera",
                      [c["id"] for c in second["categories"]])
        # Mainsail the same
        ms_rec = K.new_record()
        spec, _ = K.filter_spec(SPEC, other_info())
        ms, _ = K.mainsail_apply(s66_mainsail(), ms_rec, spec)
        names = {x["name"] for g in ms["macrogroups"].values()
                 for x in g["macros"]}
        self.assertNotIn("KILN_LIGHT", names)
        spec, _ = K.filter_spec(SPEC, other_info(light_chamber=True))
        ms, _ = K.mainsail_apply(ms, ms_rec, spec)
        names = {x["name"] for g in ms["macrogroups"].values()
                 for x in g["macros"]}
        self.assertIn("KILN_LIGHT", names)


class ComponentNeeds(unittest.TestCase):
    make = Component.make
    console = Component.console

    def test_start_asks_kiln_os(self):
        comp, srv, db = self.make({"fluidd": {"macros": s66_fluidd()},
                                   "mainsail": {"macros": s66_mainsail()}},
                                  info=other_info())
        run(comp.component_init())
        self.assertEqual(srv.transport.calls, ["machine.kiln_os.info"])
        self.assertNotIn("kiln_light", by_name(db.data["fluidd"]["macros"]))
        run(srv.remote["kiln_macro_pack_ui"](action="status"))
        out = self.console(srv)
        self.assertTrue(any(l.startswith("// Left out, this printer doesn't "
                                         "have what they need: KILN_LIGHT")
                            for l in out), out)

    def test_ad5x_same_as_without_info(self):
        start = {"fluidd": {"macros": s66_fluidd()},
                 "mainsail": {"macros": s66_mainsail_groups()}}
        a, srv_a, db_a = self.make(copy.deepcopy(start), info=AD5X_INFO)
        b, srv_b, db_b = self.make(copy.deepcopy(start))
        run(a.component_init())
        run(b.component_init())
        self.assertEqual(db_a.data, db_b.data)
        run(srv_a.remote["kiln_macro_pack_ui"](action="status"))
        run(srv_b.remote["kiln_macro_pack_ui"](action="status"))
        self.assertEqual(self.console(srv_a), self.console(srv_b))

    def test_kiln_os_not_answering(self):
        comp, srv, db = self.make({"fluidd": {"macros": s66_fluidd()}},
                                  info=RuntimeError("No method"))
        run(comp.component_init())
        self.assertIn("kiln_light", by_name(db.data["fluidd"]["macros"]))


if __name__ == "__main__":
    unittest.main(verbosity=1)
