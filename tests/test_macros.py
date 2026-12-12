#!/usr/bin/env python3
"""The pack's macros (plugin.cfg) rendered as Klipper renders them, no
Klipper needed: refusal during a print, numbers checked, temperature caps,
the CONFIRM dialog and its button, preheat's temperature sources, light
auto over a print, the IFS buttons without Kiln's IFS module, and that
every line they send is one Klipper's G-code reader accepts.

usage: python3 tests/test_macros.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kmp  # noqa: E402
from kmp import ActionError, DELETE, printer_with, render  # noqa: E402

BUSY = ("printing", "paused")
BAD_NUMBERS = ("abc", "", "[nozzle_temperature]", "nan", "inf", "-5",
               "1e9")


def state(s):
    return printer_with(**{"print_stats|state": s})


class Camera(unittest.TestCase):
    def remote(self, name, params):
        run = render(name, params, state("standby"))
        self.assertEqual(len(run.remote), 1, run.remote)
        return run.remote[0]

    def test_calls(self):
        self.assertEqual(self.remote("KILN_CAMERA_STATUS", {}),
                         ("kiln_macro_pack_camera", {"action": "status"}))
        self.assertEqual(
            self.remote("KILN_CAMERA_SNAPSHOT", {"CAMERA": "2", "LIGHT": "1"}),
            ("kiln_macro_pack_camera", {"action": "snapshot", "camera": 2,
                                        "light": 1}))
        self.assertEqual(self.remote("KILN_CAMERA_AUTO", {}),
                         ("kiln_macro_pack_camera", {"action": "status"}))
        self.assertEqual(
            self.remote("KILN_CAMERA_AUTO", {"SNAP": "Both"}),
            ("kiln_macro_pack_camera", {"action": "auto", "snap": "both",
                                        "light": ""}))
        self.assertEqual(
            self.remote("KILN_CAMERA_AUTO", {"LIGHT": "1"}),
            ("kiln_macro_pack_camera", {"action": "auto", "snap": None,
                                        "light": "1"}))
        for name, action in (("KILN_CAMERA_ON", "start"),
                             ("KILN_CAMERA_OFF", "stop"),
                             ("KILN_CAMERA_RESTART", "restart")):
            self.assertEqual(self.remote(name, {}),
                             ("kiln_macro_pack_camera", {"action": action}))

    def test_bad_values(self):
        for name, params in (("KILN_CAMERA_SNAPSHOT", {"CAMERA": "3"}),
                             ("KILN_CAMERA_SNAPSHOT", {"CAMERA": "x"}),
                             ("KILN_CAMERA_SNAPSHOT", {"LIGHT": "2"}),
                             ("KILN_CAMERA_AUTO", {"SNAP": "always"}),
                             ("KILN_CAMERA_AUTO", {"LIGHT": "on"})):
            with self.subTest(name=name, params=params):
                with self.assertRaises(ActionError):
                    render(name, params, state("standby"))


class Refusals(unittest.TestCase):
    # What moves, heats or changes the machine: refused in a print, before
    # anything is sent (the render raises)
    CASES = [
        ("KILN_PREHEAT", {"MATERIAL": "PLA"}),
        ("KILN_PURGE", {}),
        ("KILN_BED_SOAK_CALIBRATE", {"BED": "60"}),
        ("KILN_IFS_LOAD", {"SLOT": "1"}),
        ("KILN_IFS_EJECT", {"SLOT": "1"}),
        ("KILN_IFS_PREFEED", {"SLOT": "1"}),
        ("KILN_IFS_FIND_SLOT", {}),
        ("KILN_PARK", {}),
        ("KILN_PARK", {"WHERE": "box"}),
        ("KILN_PID_TUNE", {}),
        ("KILN_SHAPER_TUNE", {}),
        ("KILN_NOZZLE_SIZE", {"SIZE": "0.6"}),
        ("KILN_NOZZLE_SIZE", {"SIZE": "0.6", "CONFIRM": "1"}),
        ("KILN_PID_TUNE", {"CONFIRM": "1"}),
        ("KILN_CAMERA_ON", {}),
        ("KILN_CAMERA_OFF", {}),
        ("KILN_CAMERA_RESTART", {}),
        ("KILN_REBOOT", {}),
        ("KILN_REBOOT", {"CONFIRM": "1"}),
        ("KILN_SHUTDOWN", {}),
        ("KILN_SHUTDOWN", {"CONFIRM": "1"}),
    ]

    def test_refused_in_a_print(self):
        for name, params in self.CASES:
            for s in BUSY:
                with self.subTest(name=name, params=params, state=s):
                    with self.assertRaises(ActionError) as cm:
                        render(name, params, state(s))
                    self.assertIn(name, str(cm.exception))

    def test_allowed_when_idle(self):
        for name, params in self.CASES:
            with self.subTest(name=name, params=params):
                run = render(name, params, state("standby"))
                self.assertTrue(run.lines or run.remote)

    def test_allowed_in_a_print(self):
        # Settings and stops stay usable during a print
        for name, params in [("KILN_LIGHT", {}), ("KILN_LIGHT_AUTO", {}),
                             ("KILN_SOUND", {"VOLUME": "50"}),
                             ("KILN_BED_SOAK", {"ENABLE": "1"}),
                             ("KILN_IFS_SLOT", {"SLOT": "1", "TYPE": "PLA"}),
                             ("KILN_IFS_REFILL", {"ENABLE": "1"}),
                             ("KILN_IFS_TOOL_MAP", {}),
                             ("KILN_IFS_STOP", {}),
                             ("KILN_NOZZLE_SIZE", {}),
                             ("KILN_MACRO_PACK_UI", {}),
                             ("KILN_CAMERA_STATUS", {}),
                             ("KILN_CAMERA_SNAPSHOT", {"LIGHT": "1"}),
                             ("KILN_CAMERA_AUTO", {"SNAP": "end"})]:
            for s in BUSY:
                with self.subTest(name=name, state=s):
                    run = render(name, params, state(s))
                    self.assertTrue(run.lines or run.remote)

    def test_pid_and_shaper_wrap_the_wizard_steps(self):
        run = render("KILN_PID_TUNE", {"CONFIRM": "1", "HEATERS": "bed"})
        self.assertEqual(run.find("SETUP_WIZARD_STEP"),
                         [{"STEP": "pid", "HEATERS": "bed", "WAIT": "1"}])
        run = render("KILN_SHAPER_TUNE", {"CONFIRM": "1"})
        self.assertEqual(run.find("SETUP_WIZARD_STEP"),
                         [{"STEP": "shaper", "WAIT": "1"}])
        with self.assertRaises(ActionError):
            render("KILN_PID_TUNE", {"HEATERS": "chamber"})


class Numbers(unittest.TestCase):
    CASES = [
        ("KILN_PREHEAT", "NOZZLE", {"BED": "60"}),
        ("KILN_PREHEAT", "BED", {"NOZZLE": "200"}),
        ("KILN_PURGE", "LENGTH", {}),
        ("KILN_PURGE", "TEMP", {}),
        ("KILN_LIGHT", "S", {}),
        ("KILN_LIGHT_AUTO", "MINUTES", {}),
        ("KILN_SOUND", "VOLUME", {}),
        ("KILN_BED_SOAK_CALIBRATE", "BED", {}),
        ("KILN_IFS_LOAD", "SLOT", {}),
        ("KILN_IFS_LOAD", "TEMP", {"SLOT": "1"}),
        ("KILN_IFS_EJECT", "SLOT", {}),
        ("KILN_IFS_PREFEED", "SLOT", {}),
        ("KILN_IFS_SLOT", "SLOT", {"TYPE": "PLA"}),
        ("KILN_IFS_SLOT", "TEMP", {"SLOT": "1"}),
        ("KILN_IFS_FIND_SLOT", "SLOT", {}),
        ("KILN_PREHEAT", "SLOT", {}),
        ("KILN_NOZZLE_SIZE", "SIZE", {}),
    ]

    def test_bad_numbers_are_errors(self):
        for name, key, other in self.CASES:
            for bad in BAD_NUMBERS:
                with self.subTest(name=name, key=key, value=bad):
                    with self.assertRaises(ActionError):
                        render(name, dict(other, **{key: bad}))

    def test_slots_whole_1_to_4(self):
        for bad in ("0", "5", "1.0", "01", "2.5"):
            with self.subTest(slot=bad):
                with self.assertRaises(ActionError):
                    render("KILN_IFS_LOAD", {"SLOT": bad})
        self.assertEqual(render("KILN_IFS_LOAD", {"SLOT": "4"}).find(
            "IFS_LOAD"), [{"SLOT": "4", "HOME": "1"}])

    def test_guard_threshold(self):
        p = printer_with(**{"ad5x_nozzle_guard": {}})
        for bad in BAD_NUMBERS + ("10",):
            with self.subTest(value=bad):
                with self.assertRaises(ActionError):
                    render("KILN_NOZZLE_GUARD", {"THRESHOLD": bad}, p)
        self.assertEqual(render("KILN_NOZZLE_GUARD", {"THRESHOLD": "300",
                                                      "ARM": "1"}, p).find(
            "NOZZLE_GUARD"), [{"ARM": "1", "THRESHOLD": "300"}])


class Caps(unittest.TestCase):
    def test_nozzle_300_or_max_temp(self):
        run = render("KILN_PREHEAT", {"NOZZLE": "300", "BED": "60"})
        self.assertEqual(run.find("M104"), [{"S": "300.0"}])
        with self.assertRaises(ActionError):
            render("KILN_PREHEAT", {"NOZZLE": "301", "BED": "60"})
        low = printer_with(**{"configfile|settings|extruder|max_temp": 280.})
        with self.assertRaises(ActionError):
            render("KILN_PREHEAT", {"NOZZLE": "290", "BED": "60"}, low)
        render("KILN_PREHEAT", {"NOZZLE": "280", "BED": "60"}, low)

    def test_bed_max_temp(self):
        render("KILN_PREHEAT", {"NOZZLE": "200", "BED": "130"})
        with self.assertRaises(ActionError):
            render("KILN_PREHEAT", {"NOZZLE": "200", "BED": "131"})

    def test_purge_temp(self):
        self.assertEqual(render("KILN_PURGE", {"TEMP": "300"}).find("M109"),
                         [{"S": "300.0"}])
        for bad in ("301", "160"):   # over the cap / too cold to extrude
            with self.assertRaises(ActionError):
                render("KILN_PURGE", {"TEMP": bad})

    def test_other_nozzle_temps(self):
        for name, p in (("KILN_IFS_LOAD", {"SLOT": "1"}),
                        ("KILN_IFS_SLOT", {"SLOT": "1"})):
            with self.assertRaises(ActionError):
                render(name, dict(p, TEMP="301"))
            render(name, dict(p, TEMP="300"))


class Confirm(unittest.TestCase):
    CASES = [
        ("KILN_NOZZLE_SIZE", {"SIZE": "0.6"}, "SET_NOZZLE_SIZE",
         {"SIZE": "0.6"}, None),
        ("KILN_PID_TUNE", {"HEATERS": "extruder"}, "SETUP_WIZARD_STEP",
         {"STEP": "pid", "HEATERS": "extruder", "WAIT": "1"}, None),
        ("KILN_SHAPER_TUNE", {}, "SETUP_WIZARD_STEP",
         {"STEP": "shaper", "WAIT": "1"}, None),
        ("KILN_BED_SOAK_CALIBRATE", {"BED": "70"}, "BED_SOAK_CALIBRATE",
         {"BED": "70"}, None),
        ("KILN_RESUME_INTERRUPTED", {}, "RESUME_INTERRUPTED",
         {"CONFIRM": "1"}, "interrupted"),
        ("KILN_CLEAR_INTERRUPTED", {}, "CLEAR_INTERRUPTED", {},
         "interrupted"),
        ("KILN_COOLDOWN", {}, "TURN_OFF_HEATERS", {}, "printing"),
    ]

    def printer(self, kind):
        if kind == "interrupted":
            return printer_with(**{"ad5x_resume": {
                "available": True, "file": "part.gcode", "z": 12.4,
                "time": 1.}})
        if kind == "printing":
            return state("printing")
        return kmp.base_printer()

    def test_asks_first_then_runs(self):
        for name, params, cmd, args, kind in self.CASES:
            with self.subTest(name=name):
                p = self.printer(kind)
                ask = render(name, params, p)
                self.assertEqual(ask.names(), ["_KILN_MACRO_PACK_ASK"])
                self.assertNotIn(cmd, ask.names())
                q = ask.find("_KILN_MACRO_PACK_ASK")[0]
                # The dialog: every line one Klipper reads, Cancel and Run
                dialog = render("_KILN_MACRO_PACK_ASK", q, p)
                msgs = [a["MSG"] for a in dialog.find("RESPOND")]
                self.assertEqual(msgs[0], "action:prompt_end")
                self.assertTrue(msgs[1].startswith("action:prompt_begin "))
                self.assertEqual(msgs[-1], "action:prompt_show")
                run_btn = [m for m in msgs if m.startswith(
                    "action:prompt_footer_button ")][-1]
                label, gcode, style = run_btn.split(" ", 1)[1].split("|")
                self.assertEqual(style, "warning")
                # The button's command runs it, the dialog closed first
                bcmd, bparams = kmp.parse(gcode)
                self.assertEqual(bcmd, name)
                self.assertEqual(bparams.get("CONFIRM"), "1")
                done = render(bcmd, bparams, p)
                self.assertEqual(done.names()[0], "_KILN_MACRO_PACK_ASK_END")
                self.assertEqual(done.find(cmd), [args])

    def test_cooldown_idle_runs_at_once(self):
        run = render("KILN_COOLDOWN")
        self.assertIn("TURN_OFF_HEATERS", run.names())
        self.assertEqual(run.find("M106"), [{"S": "255"}])
        self.assertEqual(run.find("UPDATE_DELAYED_GCODE"),
                         [{"ID": "_KILN_MACRO_PACK_COOL_TICK",
                           "DURATION": "5"}])

    def test_cooldown_step(self):
        p = printer_with(**{"extruder": {"target": 0., "temperature": 80.}})
        self.assertEqual(render("_KILN_MACRO_PACK_COOL_STEP", {}, p).names(),
                         ["UPDATE_DELAYED_GCODE"])
        p = printer_with(**{"extruder": {"target": 0., "temperature": 45.}})
        self.assertEqual(render("_KILN_MACRO_PACK_COOL_STEP", {}, p).find(
            "M106"), [{"S": "0"}])
        p = printer_with(**{"extruder": {"target": 200., "temperature": 80.}})
        run = render("_KILN_MACRO_PACK_COOL_STEP", {}, p)
        self.assertEqual(run.names(), ["RESPOND"])

    def test_nothing_to_resume(self):
        for name in ("KILN_RESUME_INTERRUPTED", "KILN_CLEAR_INTERRUPTED"):
            run = render(name, {"CONFIRM": "1"})
            self.assertEqual(run.names(), ["RESPOND"])

    def test_nozzle_size_shown_without_size(self):
        run = render("KILN_NOZZLE_SIZE")
        self.assertEqual(run.names(), ["RESPOND"])
        self.assertIn("0.4", run.find("RESPOND")[0]["MSG"])


class Power(unittest.TestCase):
    # KILN_REBOOT / KILN_SHUTDOWN: Moonraker's machine remote methods, only
    # with CONFIRM=1, never in a print
    CASES = (("KILN_REBOOT", "reboot_machine"),
             ("KILN_SHUTDOWN", "shutdown_machine"))

    def test_asks_first(self):
        for name, method in self.CASES:
            for params in ({}, {"CONFIRM": "0"}, {"CONFIRM": "yes"},
                           {"CONFIRM": ""}):
                with self.subTest(name=name, params=params):
                    ask = render(name, params)
                    self.assertEqual(ask.names(), ["_KILN_MACRO_PACK_ASK"])
                    self.assertEqual(ask.remote, [])
                    q = ask.find("_KILN_MACRO_PACK_ASK")[0]
                    self.assertEqual(kmp.parse(q["RUN"]),
                                     (name, {"CONFIRM": "1"}))
                    # The dialog's lines are ones Klipper reads
                    render("_KILN_MACRO_PACK_ASK", q)

    def test_confirmed_calls_moonraker(self):
        for name, method in self.CASES:
            with self.subTest(name=name):
                run = render(name, {"CONFIRM": "1"})
                self.assertEqual(run.remote, [(method, {})])
                self.assertEqual(run.names(), ["_KILN_MACRO_PACK_ASK_END",
                                               "RESPOND"])

    def test_never_in_a_print(self):
        # Refused before Moonraker is called: the render stops at the
        # refusal, so no remote call has been made by then
        from jinja2.sandbox import SandboxedEnvironment
        for name, method in self.CASES:
            gcode = kmp.CONFIG.get("gcode_macro " + name, "gcode")
            for s in BUSY:
                with self.subTest(name=name, state=s):
                    remote = []
                    ctx = {"params": {"CONFIRM": "1"}, "printer": state(s),
                           "action_raise_error": kmp.raise_error,
                           "action_call_remote_method":
                               lambda m, **kw: remote.append(m) or ""}
                    env = SandboxedEnvironment("{%", "%}", "{", "}")
                    with self.assertRaises(ActionError) as cm:
                        env.from_string(gcode).render(ctx)
                    self.assertIn(name, str(cm.exception))
                    self.assertEqual(remote, [])


class Preheat(unittest.TestCase):
    def temps(self, params=None, printer=None):
        run = render("KILN_PREHEAT", params or {}, printer)
        return (float(run.find("M104")[0]["S"]),
                float(run.find("M140")[0]["S"]))

    def test_loaded_slot_with_bed_temp(self):
        # Loaded slot 2: PETG 245, bed_temp 80 (spool details, API 1.12)
        self.assertEqual(self.temps(), (245., 80.))

    def test_slot_without_bed_temp_uses_table(self):
        self.assertEqual(self.temps({"SLOT": "1"}), (215., 60.))

    def test_slot_without_temp_uses_table(self):
        self.assertEqual(self.temps({"SLOT": "4"}), (250., 100.))

    def test_material_wins_over_slot(self):
        self.assertEqual(self.temps({"MATERIAL": "pla"}), (210., 60.))
        self.assertEqual(self.temps({"MATERIAL": "PLA", "SLOT": "2"}),
                         (210., 60.))

    def test_given_temperatures_win(self):
        self.assertEqual(self.temps({"MATERIAL": "PETG", "NOZZLE": "230"}),
                         (230., 75.))
        self.assertEqual(self.temps({"NOZZLE": "200", "BED": "0"}),
                         (200., 0.))

    def test_no_source_is_an_error(self):
        with self.assertRaises(ActionError):
            render("KILN_PREHEAT", {"SLOT": "3"})        # empty slot
        noifs = printer_with(**{"ifs": DELETE, "ifs_materials": DELETE})
        with self.assertRaises(ActionError):
            render("KILN_PREHEAT", {}, noifs)
        self.assertEqual(self.temps({"MATERIAL": "ABS"}, noifs),
                         (250., 100.))
        with self.assertRaises(ActionError):
            render("KILN_PREHEAT", {"MATERIAL": "WOOD"})

    def test_wait(self):
        run = render("KILN_PREHEAT", {"MATERIAL": "PLA", "WAIT": "1"})
        self.assertEqual(run.names()[-2:], ["M190", "M109"])
        run = render("KILN_PREHEAT", {"MATERIAL": "PLA"})
        self.assertNotIn("M109", run.names())


class LightAuto(unittest.TestCase):
    def setUp(self):
        self.p = kmp.base_printer()
        self.p["save_variables"]["variables"] = {
            "kiln_light_auto": 1, "kiln_light_auto_minutes": 0.25}

    def tick(self, print_state):
        """One timer tick at PRINT_STATE: the light commands it sent"""
        self.p["print_stats"]["state"] = print_state
        run = render("_KILN_MACRO_PACK_LIGHT_STEP", {}, self.p)
        st = self.p["gcode_macro _KILN_MACRO_PACK_LIGHT_STATE"]
        for a in run.find("SET_GCODE_VARIABLE"):
            import ast
            st[a["VARIABLE"]] = ast.literal_eval(a["VALUE"])
        self.rearm = bool(run.find("UPDATE_DELAYED_GCODE"))
        return [a["WHITE"] for a in run.find("SET_LED")]

    def test_a_print(self):
        self.assertEqual(self.tick("standby"), [])
        self.assertEqual(self.tick("printing"), ["1"])      # start: on
        self.assertEqual(self.tick("printing"), [])         # never again
        self.assertEqual(self.tick("paused"), [])
        self.assertEqual(self.tick("printing"), [])         # resume: no start
        self.assertEqual(self.tick("complete"), [])         # 15 s to go
        self.assertEqual(self.tick("complete"), [])
        self.assertEqual(self.tick("complete"), [])
        self.assertEqual(self.tick("complete"), ["0"])      # 3 ticks of 5 s
        self.assertEqual(self.tick("complete"), [])
        self.assertTrue(self.rearm)

    def test_new_print_cancels_the_off(self):
        self.tick("printing")
        self.tick("cancelled")
        self.assertEqual(self.tick("printing"), ["1"])
        self.assertEqual([self.tick("printing") for _ in range(5)],
                         [[]] * 5)

    def test_zero_minutes_off_at_once(self):
        self.p["save_variables"]["variables"]["kiln_light_auto_minutes"] = 0
        self.tick("printing")
        self.assertEqual(self.tick("error"), ["0"])

    def test_off_does_nothing(self):
        self.p["save_variables"]["variables"]["kiln_light_auto"] = 0
        self.assertEqual(self.tick("printing"), [])
        self.assertFalse(self.rearm)

    def test_no_light(self):
        del self.p["led chamber_led"]
        self.assertEqual(self.tick("printing"), [])
        with self.assertRaises(ActionError):
            render("KILN_LIGHT_AUTO", {"ENABLE": "1"}, self.p)

    def test_enable_saves_and_starts(self):
        run = render("KILN_LIGHT_AUTO", {"ENABLE": "1", "MINUTES": "10"},
                     state("printing"))
        self.assertEqual(run.find("SAVE_VARIABLE"), [
            {"VARIABLE": "kiln_light_auto", "VALUE": "1"},
            {"VARIABLE": "kiln_light_auto_minutes", "VALUE": "10.0"}])
        # A print already running doesn't count as a start
        last = [a for a in run.find("SET_GCODE_VARIABLE")
                if a["VARIABLE"] == "last"]
        self.assertEqual(last[0]["VALUE"], '"printing"')
        self.assertTrue(run.find("UPDATE_DELAYED_GCODE"))
        with self.assertRaises(ActionError):
            render("KILN_LIGHT_AUTO", {"ENABLE": "yes"})


class Light(unittest.TestCase):
    def test_toggle_and_level(self):
        self.assertEqual(render("KILN_LIGHT").find("SET_LED"),
                         [{"LED": "chamber_led", "WHITE": "1"}])
        on = printer_with(**{"led chamber_led": {"color_data": [[0, 0, 0, 1.]]}})
        self.assertEqual(render("KILN_LIGHT", {}, on).find("SET_LED")[0][
            "WHITE"], "0")
        self.assertEqual(render("KILN_LIGHT", {"S": "40"}).find("SET_LED")[0][
            "WHITE"], "0.4")
        with self.assertRaises(ActionError):
            render("KILN_LIGHT", {}, printer_with(**{"led chamber_led": DELETE}))

    def test_sound(self):
        run = render("KILN_SOUND", {"ENABLE": "1", "VOLUME": "60",
                                    "TEST": "1"})
        self.assertEqual(run.find("SOUND_SETUP"), [{"ENABLE": "1",
                                                     "VOLUME": "60"}])
        self.assertEqual(run.find("PLAY_SOUND"), [{"EVENT": "complete"}])
        self.assertEqual(render("KILN_SOUND").find("SOUND_SETUP"), [{}])


class Ifs(unittest.TestCase):
    NAMES = ("KILN_IFS_LOAD", "KILN_IFS_EJECT", "KILN_IFS_PREFEED",
             "KILN_IFS_SLOT", "KILN_IFS_REFILL", "KILN_IFS_TOOL_MAP",
             "KILN_IFS_FIND_SLOT", "KILN_IFS_STOP")

    def test_without_kilns_ifs_module(self):
        noifs = printer_with(**{"ifs": DELETE, "ifs_materials": DELETE})
        for name in self.NAMES:
            with self.subTest(name=name):
                with self.assertRaises(ActionError) as cm:
                    render(name, {"SLOT": "1", "TYPE": "PLA"}, noifs)
                self.assertIn("IFS module is off", str(cm.exception))

    def test_commands(self):
        self.assertEqual(render("KILN_IFS_EJECT", {"SLOT": "3"}).find(
            "IFS_EJECT"), [{"SLOT": "3", "HOME": "1"}])
        self.assertEqual(render("KILN_IFS_PREFEED", {"SLOT": "4"}).find(
            "IFS_PREFEED"), [{"CHANNEL": "4"}])
        self.assertEqual(render("KILN_IFS_LOAD", {"SLOT": "1", "TEMP": "230"})
                         .find("IFS_LOAD"), [{"SLOT": "1", "HOME": "1",
                                              "TEMP": "230"}])
        self.assertEqual(render("KILN_IFS_REFILL", {"MATCH": "Similar"}).find(
            "IFS_AUTO_REFILL"), [{"MATCH": "similar"}])
        self.assertEqual(render("KILN_IFS_TOOL_MAP", {"MODE": "loaded"}).find(
            "IFS_MAP_MODE"), [{"MODE": "loaded"}])
        run = render("KILN_IFS_FIND_SLOT", {"SLOT": "2"})
        self.assertEqual(run.names(), ["IFS_FIND_HEAD_SLOT", "IFS_UNLOAD"])
        self.assertEqual(run.find("IFS_FIND_HEAD_SLOT"),
                         [{"HOME": "1", "SLOT": "2"}])
        self.assertEqual(run.find("IFS_UNLOAD"), [{"SLOT": "2", "HOME": "1"}])
        self.assertEqual(render("KILN_IFS_FIND_SLOT").find(
            "IFS_FIND_HEAD_SLOT"), [{"HOME": "1"}])
        self.assertEqual(render("KILN_IFS_FIND_SLOT").names(),
                         ["IFS_FIND_HEAD_SLOT"])
        with self.assertRaises(ActionError):
            render("KILN_IFS_TOOL_MAP", {"MODE": "auto"})
        with self.assertRaises(ActionError):
            render("KILN_IFS_REFILL", {"MATCH": "close"})

    def test_find_slot_named_unloads(self):
        # SLOT=: recorded, then unloaded, as the button says; with a strand
        # in the tube above the toolhead sensor, IFS_FIND_HEAD_SLOT SLOT=
        # pulls it back itself and IFS_UNLOAD would be refused
        blocked = printer_with(**{"ifs|tube_blocked": True})
        run = render("KILN_IFS_FIND_SLOT", {"SLOT": "3"}, blocked)
        self.assertEqual(run.names(), ["IFS_FIND_HEAD_SLOT"])
        self.assertEqual(run.find("IFS_FIND_HEAD_SLOT"),
                         [{"HOME": "1", "SLOT": "3"}])
        clear = printer_with(**{"ifs|tube_blocked": False})
        self.assertEqual(render("KILN_IFS_FIND_SLOT", {"SLOT": "3"},
                                clear).find("IFS_UNLOAD"),
                         [{"SLOT": "3", "HOME": "1"}])
        for bad in ("0", "5", "x", "", "2.0", "[initial_tool]"):
            with self.subTest(slot=bad):
                with self.assertRaises(ActionError):
                    render("KILN_IFS_FIND_SLOT", {"SLOT": bad})

    def test_slot_material(self):
        run = render("KILN_IFS_SLOT", {"SLOT": "1", "TYPE": "pla",
                                       "COLOR": "ff0000", "TEMP": "215"})
        self.assertEqual(run.find("IFS_SET_MATERIAL"), [
            {"SLOT": "1", "TYPE": "PLA", "COLOR": "FF0000", "TEMP": "215"}])
        self.assertEqual(render("KILN_IFS_SLOT", {"SLOT": "2", "TYPE":
                                                  "PETG-CF"}).find(
            "IFS_SET_MATERIAL"), [{"SLOT": "2", "TYPE": "PETG-CF"}])
        # Nothing can ride along into IFS_SET_MATERIAL's other parameters
        for p in ({"TYPE": "PLA SLOT=2"}, {"TYPE": 'PLA"'}, {"TYPE": ""},
                  {"TYPE": "X" * 17}, {"COLOR": "GG0000"},
                  {"COLOR": "FF00"}, {"COLOR": "FF0000 TYPE=ABS"}, {}):
            with self.subTest(params=p):
                with self.assertRaises(ActionError):
                    render("KILN_IFS_SLOT", dict(p, SLOT="1"))


class Motion(unittest.TestCase):
    def test_park_front(self):
        run = render("KILN_PARK")
        self.assertEqual(run.names(), ["_KILN_MACRO_PACK_LIFT", "G1", "M400"])
        self.assertEqual(run.find("_KILN_MACRO_PACK_LIFT"),
                         [{"Z": "100", "OUT": "1"}])
        self.assertEqual(run.find("G1"), [{"X": "107.5", "Y": "10",
                                           "F": "9000"}])

    def test_park_homes_first(self):
        p = printer_with(**{"toolhead|homed_axes": ""})
        self.assertEqual(render("KILN_PARK", {"WHERE": "center"}, p).names()[0],
                         "G28")
        self.assertEqual(render("KILN_PURGE", {}, p).names()[:2],
                         ["G28", "_KILN_MACRO_PACK_LIFT"])

    def test_park_box_and_bad_where(self):
        run = render("KILN_PARK", {"WHERE": "box"})
        self.assertEqual(run.names(), ["_KILN_MACRO_PACK_LIFT", "_PURGE_BOX",
                                       "M400"])
        with self.assertRaises(ActionError):
            render("KILN_PARK", {"WHERE": "home"})

    def test_lift_never_lowers(self):
        p = printer_with(**{"toolhead|position|z": 3.})
        self.assertEqual(render("_KILN_MACRO_PACK_LIFT", {"Z": "5"}, p).find(
            "G1"), [{"Z": "5.0", "F": "600"}])
        p = printer_with(**{"toolhead|position|z": 50.})
        self.assertEqual(render("_KILN_MACRO_PACK_LIFT", {"Z": "5"}, p).find(
            "G1"), [])
        p = printer_with(**{"toolhead|position|z": 50.})
        self.assertEqual(render("_KILN_MACRO_PACK_LIFT", {"Z": "500"}, p).find(
            "G1"), [{"Z": "230.0", "F": "600"}])

    def test_lift_leaves_the_box(self):
        p = printer_with(**{"toolhead|position|y": 229., "toolhead|position|z": 20.})
        self.assertEqual(render("_KILN_MACRO_PACK_LIFT", {"Z": "10", "OUT": "1"},
                                p).find("G1"), [{"Y": "220.0", "F": "3000"}])

    def test_purge(self):
        run = render("KILN_PURGE", {"LENGTH": "50"})
        names = run.names()
        self.assertEqual(names[:3], ["_KILN_MACRO_PACK_LIFT", "_PURGE_BOX",
                                     "M109"])
        self.assertEqual(run.find("M109"), [{"S": "245.0"}])  # loaded slot 2
        self.assertIn({"E": "50.0", "F": "300"}, run.find("G1"))
        self.assertIn("_PURGE_WIPE", names)
        # Back into the box after the wipe (it ends in front of it): a pure
        # Y move, the fan already off; the nozzle stays hot over the box
        i = names.index("_PURGE_WIPE")
        self.assertEqual(names[i:i + 4], ["_PURGE_WIPE", "M106", "G1", "M400"])
        self.assertEqual(run.cmds[i + 2], ("G1", {"Y": "229.0", "F": "3000"}))
        self.assertEqual(names[-1], "RESPOND")
        moved = printer_with(**{"gcode_macro _PURGE_BOX_POS|dy": -4.5})
        run = render("KILN_PURGE", {}, moved)
        self.assertEqual(run.find("G1")[-1], {"Y": "224.5", "F": "3000"})
        # The next move out (KILN_PARK) leaves along Y first
        inbox = printer_with(**{"toolhead|position|y": 224.5,
                                "toolhead|position|z": 5.,
                                "gcode_macro _PURGE_BOX_POS|dy": -4.5})
        self.assertEqual(render("_KILN_MACRO_PACK_LIFT",
                                {"Z": "100", "OUT": "1"}, inbox).find("G1"),
                         [{"Z": "100.0", "F": "600"},
                          {"Y": "215.5", "F": "3000"}])
        noifs = printer_with(**{"ifs": DELETE, "ifs_materials": DELETE})
        self.assertEqual(render("KILN_PURGE", {}, noifs).find("M109"),
                         [{"S": "220.0"}])
        hot = printer_with(**{"ifs": DELETE, "extruder|target": 235.})
        self.assertEqual(render("KILN_PURGE", {}, hot).find("M109"),
                         [{"S": "235.0"}])
        for bad in ("0", "151"):
            with self.assertRaises(ActionError):
                render("KILN_PURGE", {"LENGTH": bad})


class Other(unittest.TestCase):
    def test_guard_plugin_off(self):
        run = render("KILN_NOZZLE_GUARD", {"ARM": "1"})
        self.assertEqual(run.names(), ["RESPOND"])

    def test_ui_remote_method(self):
        for a in ("status", "apply", "remove"):
            run = render("KILN_MACRO_PACK_UI", {"ACTION": a})
            self.assertEqual(run.remote, [("kiln_macro_pack_ui",
                                           {"action": a})])
        self.assertEqual(render("KILN_MACRO_PACK_UI").remote[0][1],
                         {"action": "status"})
        with self.assertRaises(ActionError):
            render("KILN_MACRO_PACK_UI", {"ACTION": "wipe"})

    def test_soak_switch(self):
        self.assertEqual(render("KILN_BED_SOAK", {"ENABLE": "0"}).find(
            "BED_SOAK_ENABLE"), [{"ENABLE": "0"}])
        with self.assertRaises(ActionError):
            render("KILN_BED_SOAK", {"ENABLE": "2"})


def plugins_status(old=False):
    """printer.ad5x_plugins as Kiln OS 1.2 (plugin API 1.17) reports it, or
    OLD: as 1.0.1 (1.12) does, without catalog_info, update and commit"""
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
        "enabled": ["notify", "zmod-compat", "gone"],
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
        },
        "catalog": {
            "notify": entry("Notifications", "x", installed=True),
            "power-relay": entry("Power relay", "x", community=True,
                                 author="someone", installed=True),
            "timelapse": entry("Timelapse", "Videos | from the camera"),
            "webslicer": entry("Kiln Fire", "A slicer", community=True,
                               author='A "B"'),
            "edge": entry("Edge", "x", requires_os="1.99",
                          compatible=False),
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


def plugins_printer(state_="standby", old=False):
    return printer_with(**{"print_stats|state": state_,
                           "ad5x_plugins": plugins_status(old)})


class Dialog:
    """A rendered KILN_PLUGINS page: what Fluidd and Mainsail draw"""
    def __init__(self, run):
        self.run = run
        self.msgs = [a["MSG"] for c, a in run.cmds
                     if c == "RESPOND" and a.get("TYPE") == "command"]
        self.title = None
        self.texts, self.buttons, self.footer = [], [], []
        for m in self.msgs:
            kind, _, rest = m.partition(" ")
            if kind == "action:prompt_begin":
                self.title = rest
            elif kind == "action:prompt_text":
                self.texts.append(rest)
            elif kind in ("action:prompt_button",
                          "action:prompt_footer_button"):
                parts = rest.split("|")
                assert len(parts) == 3, "button %r" % (m,)
                (self.buttons if kind == "action:prompt_button"
                 else self.footer).append(tuple(parts))

    def all_buttons(self):
        return self.buttons + self.footer

    def button(self, label):
        found = [b for b in self.all_buttons() if b[0] == label]
        assert len(found) == 1, (label, self.all_buttons())
        return found[0]

    def labels(self, footer=False):
        return [b[0] for b in (self.footer if footer else self.buttons)]


def page(params=None, printer=None):
    return Dialog(render("KILN_PLUGINS", params or {},
                         printer or plugins_printer()))


def press(button, printer=None):
    """The button's command as Fluidd sends it, rendered"""
    cmd, params = kmp.parse(button[1])
    if cmd == "_KILN_MACRO_PACK_ASK_END":
        return render(cmd, params, printer or plugins_printer())
    assert cmd == "KILN_PLUGINS", button
    return render(cmd, params, printer or plugins_printer())


class Plugins(unittest.TestCase):
    def check_lines(self, d):
        # A dialog of its own, closed before it starts and shown at the end
        self.assertEqual(d.msgs[0], "action:prompt_end")
        self.assertTrue(d.msgs[1].startswith("action:prompt_begin "))
        self.assertEqual(d.msgs[-1], "action:prompt_show")
        for m in d.msgs:
            for bad in '"\\\n\r#;*':
                self.assertNotIn(bad, m)

    def test_main_page(self):
        d = page()
        self.check_lines(d)
        self.assertEqual(d.title, "Plugins")
        self.assertEqual(d.buttons, [
            # Marks in order while the label fits 36 characters: needs
            # newer OS doesn't, so community (after it) is left out too
            ("future 2.0 - off", "KILN_PLUGINS PLUGIN=future", "error"),
            ("Notifications 1.4.2 - on, update",
             "KILN_PLUGINS PLUGIN=notify", "warning"),
            ("Power relay 0.2.0 - off, root",
             "KILN_PLUGINS PLUGIN=power-relay", "secondary"),
            ("zmod-compat 1.4.0 - on", "KILN_PLUGINS PLUGIN=zmod-compat",
             "primary"),
            ("gone - on, missing", "KILN_PLUGINS PLUGIN=gone", "error")])
        self.assertEqual(d.footer, [
            ("Install more", "KILN_PLUGINS PAGE=install", "primary"),
            ("Check for updates", "KILN_PLUGINS ACTION=catalog", "info"),
            ("Close", "_KILN_MACRO_PACK_ASK_END", "secondary")])
        self.assertIn("5 installed, 3 on, 1 with an update", d.texts[0])
        self.assertEqual(page({"PAGE": "main"}).msgs, d.msgs)

    def test_busy_job_shown(self):
        p = plugins_printer()
        p["ad5x_plugins"]["job"] = {"name": "x", "action": "install",
                                    "state": "running",
                                    "message": "install x | cloning"}
        self.assertIn("Busy: install x / cloning", page({}, p).texts)

    def test_plugin_pages(self):
        d = page({"PLUGIN": "notify"})
        self.check_lines(d)
        self.assertEqual(d.title, "Notifications")
        # The description's | " ; # * \ and line break can't break a line
        self.assertEqual(d.texts[0], "Alerts / Telegram, 'fast' 1 new/ next")
        self.assertIn("An update is available.", d.texts)
        self.assertEqual(d.labels(), ["Update", "Disable", "Remove"])
        self.assertEqual(d.labels(True), ["Back", "Close"])
        self.assertEqual(d.button("Back")[1], "KILN_PLUGINS")
        # Comes with Kiln OS: only switched off, no update, no remove
        d = page({"PLUGIN": "zmod-compat"})
        self.assertEqual(d.labels(), ["Disable"])
        self.assertIn("Comes with Kiln OS.", d.texts[1])
        # Needs a newer Kiln OS: no Enable
        d = page({"PLUGIN": "future"})
        self.assertEqual(d.labels(), ["Remove"])
        self.assertTrue(any("Needs plugin API 1.99, this Kiln OS has 1.17"
                            in t for t in d.texts), d.texts)
        # Root scripts and community
        d = page({"PLUGIN": "power-relay"})
        self.assertEqual(d.labels(), ["Enable (needs root)", "Remove"])
        self.assertIn("Community plugin by someone", d.texts[1])
        self.assertTrue(any("as root" in t for t in d.texts))
        # On but its folder gone: Disable takes it out
        d = page({"PLUGIN": "gone"})
        self.assertEqual(d.labels(), ["Disable"])
        with self.assertRaises(ActionError):
            page({"PLUGIN": "nope"})

    def test_install_page(self):
        d = page({"PAGE": "install"})
        self.check_lines(d)
        # Not installed, runs on this Kiln OS; a community one says so
        # The buttons say only Install: the text line above names it
        self.assertEqual(d.buttons, [
            ("Install", "KILN_PLUGINS ACTION=install PLUGIN=timelapse",
             "primary"),
            ("Install", "KILN_PLUGINS ACTION=install PLUGIN=webslicer",
             "info")])
        self.assertIn("Timelapse: Videos / from the camera", d.texts)
        self.assertIn("Kiln Fire (community, by A 'B'): A slicer", d.texts)
        self.assertIn("1 more need a newer Kiln OS.", d.texts)
        self.assertEqual(d.labels(True), ["Back", "Close"])

    LONG_DESC = ("Scan a spool's NFC/RFID tag, pick the IFS slot, and its "
                 "material, colour and Spoolman spool are set (needs a USB "
                 "NFC reader such as the ACR122U)")
    LONG_TITLE = "NFC filament tags (LaneTag for Klipper)"

    def long_printer(self):
        p = plugins_printer()
        st = p["ad5x_plugins"]
        st["catalog"]["ff_nfc"] = dict(st["catalog"]["timelapse"],
                                       title=self.LONG_TITLE,
                                       description=self.LONG_DESC)
        st["catalog"]["webslicer"]["title"] = \
            "Kiln Fire (slice from your phone)"
        st["available"]["webslicer"] = dict(
            st["available"]["power-relay"], version="0.6.1",
            community=False)
        st["catalog"]["webslicer"]["installed"] = True
        st["enabled"].append("webslicer")
        st["catalog"]["pushraker"] = dict(
            st["catalog"]["timelapse"], title="pushraker notifications")
        st["available"]["pushraker"] = dict(
            st["available"]["notify"], version="1.10.12")
        st["catalog"]["huge"] = dict(st["catalog"]["timelapse"],
                                     title="Supercalifragilisticexpialidocious")
        st["available"]["huge"] = dict(st["available"]["zmod-compat"])
        return p

    def test_long_text_cut_at_a_word(self):
        d = page({"PAGE": "install"}, self.long_printer())
        line = [t for t in d.texts if t.startswith(self.LONG_TITLE)][0]
        desc = line.split(": ", 1)[1]
        # 120 characters at most, cut at a space, three dots added
        self.assertEqual(desc, "Scan a spool's NFC/RFID tag, pick the IFS "
                         "slot, and its material, colour and Spoolman "
                         "spool are set (needs a USB NFC...")
        self.assertLessEqual(len(desc), 120)
        self.assertTrue(self.LONG_DESC.startswith(desc[:-3]))
        self.assertEqual(self.LONG_DESC[len(desc) - 3], " ")
        # Text that fits stays as it is, without dots
        self.assertIn("Timelapse: Videos / from the camera", d.texts)
        # Exactly the room: kept whole
        p = plugins_printer()
        p["ad5x_plugins"]["available"]["notify"]["description"] = "x" * 199 \
            + "y"
        self.assertEqual(page({"PLUGIN": "notify"}, p).texts[0],
                         "x" * 199 + "y")
        # One word longer than the room: cut inside it, with the dots
        p["ad5x_plugins"]["available"]["notify"]["description"] = "x" * 250
        self.assertEqual(page({"PLUGIN": "notify"}, p).texts[0],
                         "x" * 197 + "...")
        # Never a cut that leaves | " ; or a line break behind
        p["ad5x_plugins"]["available"]["notify"]["description"] = \
            ("word " * 39) + 'a|b "c"; d\ne'
        t = page({"PLUGIN": "notify"}, p).texts[0]
        self.assertTrue(t.endswith("..."), t)
        self.assertLessEqual(len(t), 200)

    def test_long_title_buttons(self):
        p = self.long_printer()
        d = page({}, p)
        self.check_lines(d)
        labels = {b[1].split("=")[1]: b[0] for b in d.buttons}
        for name, label in labels.items():
            self.assertLessEqual(len(label), 36, label)
        # The bracketed part goes first; version and marks stay
        self.assertEqual(labels["webslicer"], "Kiln Fire 0.6.1 - on, root")
        # Then the title is cut at a word
        self.assertEqual(labels["pushraker"],
                         "pushraker... 1.10.12 - off, update")
        # One long word: cut inside it, with the dots
        self.assertEqual(labels["huge"],
                         "Supercalifragilistice... 1.4.0 - off")
        # Short titles untouched
        self.assertEqual(labels["notify"], "Notifications 1.4.2 - on, update")
        # The Install page: the title whole in the text line, Install only
        d = page({"PAGE": "install"}, p)
        self.assertTrue(any(t.startswith(self.LONG_TITLE + ": ")
                            for t in d.texts), d.texts)
        self.assertEqual(set(d.labels()), {"Install"})
        # The plugin's own page keeps up to 40 characters in its title
        self.assertEqual(page({"PLUGIN": "webslicer"}, p).title,
                         "Kiln Fire (slice from your phone)")

    def follow(self, start, printer=None):
        """Press the warning/error footer button until a page sends Kiln's
        command: the pages seen and the last run"""
        seen, run = [], render("KILN_PLUGINS", start,
                               printer or plugins_printer())
        while run.names().count("RESPOND") > 1:
            d = Dialog(run)
            self.check_lines(d)
            seen.append(d)
            go = [b for b in d.footer if b[2] in ("warning", "error")]
            self.assertEqual(len(go), 1, d.footer)
            back = d.button("Back")
            self.assertIn(kmp.parse(back[1])[0], ("KILN_PLUGINS",))
            run = press(go[0], printer)
        return seen, run

    def test_buttons_ask_then_run(self):
        cases = [
            ({"ACTION": "install", "PLUGIN": "timelapse"},
             ("INSTALL_PLUGIN", {"NAME": "timelapse", "ENABLE": "1"})),
            ({"ACTION": "update", "PLUGIN": "notify"},
             ("UPDATE_PLUGIN", {"NAME": "notify"})),
            ({"ACTION": "disable", "PLUGIN": "notify"},
             ("DISABLE_PLUGIN", {"NAME": "notify"})),
            ({"ACTION": "remove", "PLUGIN": "future"},
             ("REMOVE_PLUGIN", {"NAME": "future"})),
            ({"ACTION": "disable", "PLUGIN": "gone"},
             ("DISABLE_PLUGIN", {"NAME": "gone"})),
        ]
        p = plugins_printer()
        p["ad5x_plugins"]["available"]["future"]["compatible"] = True
        cases.append(({"ACTION": "enable", "PLUGIN": "future"},
                      ("ENABLE_PLUGIN", {"NAME": "future"})))
        for start, want in cases:
            with self.subTest(start=start):
                seen, run = self.follow(start, p)
                self.assertEqual(len(seen), 1)     # one question
                self.assertEqual(run.names(), ["RESPOND", want[0]])
                self.assertEqual(run.cmds[0][1]["MSG"], "action:prompt_end")
                self.assertEqual(run.cmds[1], want)

    def test_page_buttons_lead_to_actions(self):
        # Every button on every page is a command the menu takes
        for start in ({}, {"PAGE": "install"}, {"PLUGIN": "notify"},
                      {"PLUGIN": "power-relay"}, {"PLUGIN": "future"},
                      {"PLUGIN": "zmod-compat"}, {"PLUGIN": "gone"}):
            for b in page(start).all_buttons():
                with self.subTest(start=start, button=b[0]):
                    run = press(b)
                    self.assertTrue(run.lines)

    def test_root_asks_twice(self):
        seen, run = self.follow({"ACTION": "enable",
                                 "PLUGIN": "power-relay"})
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[0].title, "Enable Power relay?")
        self.assertEqual(seen[1].title, "Power relay runs scripts as root")
        self.assertTrue(any("its author" in t for t in seen[1].texts))
        last = seen[1].button("Enable (needs root)")
        self.assertEqual(kmp.parse(last[1]), ("KILN_PLUGINS", {
            "ACTION": "enable", "PLUGIN": "power-relay", "CONFIRM": "1",
            "ROOT": "1"}))
        self.assertEqual(run.cmds[1], ("ENABLE_PLUGIN", {
            "NAME": "power-relay", "ROOT": "1"}))
        # CONFIRM=1 alone stops at the root question; ROOT=1 alone asks
        run = render("KILN_PLUGINS", {"ACTION": "enable",
                                      "PLUGIN": "power-relay",
                                      "CONFIRM": "1"}, plugins_printer())
        self.assertNotIn("ENABLE_PLUGIN", run.names())
        run = render("KILN_PLUGINS", {"ACTION": "enable",
                                      "PLUGIN": "power-relay", "ROOT": "1"},
                     plugins_printer())
        self.assertNotIn("ENABLE_PLUGIN", run.names())
        # Without root scripts ROOT=1 is never sent
        p = plugins_printer()
        p["ad5x_plugins"]["available"]["future"]["compatible"] = True
        run = render("KILN_PLUGINS", {"ACTION": "enable", "PLUGIN": "future",
                                      "CONFIRM": "1", "ROOT": "1"}, p)
        self.assertEqual(run.cmds[1], ("ENABLE_PLUGIN", {"NAME": "future"}))

    def test_install_never_accepts_root(self):
        seen, run = self.follow({"ACTION": "install",
                                 "PLUGIN": "webslicer"})
        self.assertNotIn("ROOT", run.cmds[1][1])
        self.assertTrue(any("community plugin by A 'B'" in t
                            for t in seen[0].texts), seen[0].texts)
        self.assertTrue(any("stays off" in t for t in seen[0].texts))

    def test_refused_in_a_print(self):
        for s in BUSY:
            p = plugins_printer(s)
            for action, name in (("install", "timelapse"),
                                 ("update", "notify"),
                                 ("enable", "power-relay"),
                                 ("disable", "notify"),
                                 ("remove", "notify")):
                for extra in ({}, {"CONFIRM": "1"},
                              {"CONFIRM": "1", "ROOT": "1"}):
                    with self.subTest(state=s, action=action, extra=extra):
                        with self.assertRaises(ActionError) as cm:
                            render("KILN_PLUGINS", dict(
                                extra, ACTION=action, PLUGIN=name), p)
                        self.assertIn("not during a print", str(cm.exception))
            # Viewing works; no button that changes anything
            for start in ({}, {"PAGE": "install"}, {"PLUGIN": "notify"},
                          {"PLUGIN": "power-relay"}):
                with self.subTest(state=s, start=start):
                    d = page(start, p)
                    self.check_lines(d)
                    for b in d.all_buttons():
                        self.assertNotRegex(
                            b[1], r"ACTION=(install|update|enable|disable"
                            r"|remove)")
            self.assertTrue(any("print is running" in t
                                for t in page({"PLUGIN": "notify"}, p).texts))
            # The plugin list check doesn't restart anything
            run = render("KILN_PLUGINS", {"ACTION": "catalog"}, p)
            self.assertIn("UPDATE_PLUGIN_CATALOG", run.names())

    def test_catalog_check(self):
        run = render("KILN_PLUGINS", {"ACTION": "catalog"}, plugins_printer())
        self.assertEqual(run.names(), ["RESPOND", "UPDATE_PLUGIN_CATALOG",
                                       "RESPOND"])
        self.assertEqual(run.cmds[0][1]["MSG"], "action:prompt_end")

    def test_older_kiln_os(self):
        # Plugin API 1.12: no update field (not the dict's update method
        # taken for it), no Check for updates, a hint instead
        p = plugins_printer(old=True)
        d = page({}, p)
        self.check_lines(d)
        self.assertEqual(d.labels(True), ["Install more", "Close"])
        for b in d.buttons:
            self.assertNotIn("update", b[0])
        self.assertNotIn("with an update", d.texts[0])
        d = page({"PLUGIN": "notify"}, p)
        self.assertEqual(d.labels(), ["Disable", "Remove"])
        self.assertTrue(any("UPDATE_PLUGIN NAME=notify" in t
                            for t in d.texts), d.texts)
        self.assertEqual(page({"PLUGIN": "gone"}, p).labels(), ["Disable"])
        with self.assertRaises(ActionError) as cm:
            render("KILN_PLUGINS", {"ACTION": "catalog"}, p)
        self.assertIn("plugin API 1.17", str(cm.exception))
        # The rest works as on 1.17
        seen, run = self.follow({"ACTION": "enable", "PLUGIN": "power-relay"},
                                p)
        self.assertEqual(run.cmds[1], ("ENABLE_PLUGIN", {
            "NAME": "power-relay", "ROOT": "1"}))
        self.assertEqual(len(page({"PAGE": "install"}, p).buttons), 2)

    def test_bad_requests(self):
        p = plugins_printer()
        for params in ({"ACTION": "wipe"}, {"PAGE": "all"},
                       {"ACTION": "update"},
                       {"ACTION": "install", "PLUGIN": "nope"},
                       {"ACTION": "install", "PLUGIN": "notify"},
                       {"ACTION": "install", "PLUGIN": "edge"},
                       {"ACTION": "remove", "PLUGIN": "zmod-compat"},
                       {"ACTION": "update", "PLUGIN": "zmod-compat"},
                       {"ACTION": "enable", "PLUGIN": "future"},
                       {"ACTION": "enable", "PLUGIN": "notify"},
                       {"ACTION": "disable", "PLUGIN": "power-relay"},
                       {"ACTION": "remove", "PLUGIN": "gone"},
                       {"ACTION": "remove", "PLUGIN": "notify x=1"}):
            for extra in ({}, {"CONFIRM": "1"}):
                with self.subTest(params=params, extra=extra):
                    with self.assertRaises(ActionError) as cm:
                        render("KILN_PLUGINS", dict(params, **extra), p)
                    self.assertIn("KILN_PLUGINS", str(cm.exception))
        with self.assertRaises(ActionError):
            render("KILN_PLUGINS", {}, printer_with(**{
                "print_stats|state": "standby"}))

    def test_macro_pack_warns_about_its_groups(self):
        p = plugins_printer()
        p["ad5x_plugins"]["available"]["macro-pack"] = dict(
            p["ad5x_plugins"]["available"]["notify"], description="Macros")
        p["ad5x_plugins"]["enabled"].append("macro-pack")
        for action in ("disable", "remove"):
            d = Dialog(render("KILN_PLUGINS", {"ACTION": action,
                                               "PLUGIN": "macro-pack"}, p))
            self.assertTrue(any("KILN_MACRO_PACK_UI ACTION=remove" in t
                                for t in d.texts), d.texts)


# Printers other than the AD5X (pack 1.5): no heated bed, two extruders,
# and plugin API 1.22's plugin rules. The AD5X's answers are
# tests/test_golden.py's.

def no_bed():
    return printer_with(**{"heater_bed": DELETE,
                           "configfile|settings|heater_bed": DELETE})


def two_extruders(active="extruder1"):
    p = printer_with(**{"toolhead|extruder": active})
    p["configfile"]["settings"]["extruder1"] = {"max_temp": 280.,
                                               "min_extrude_temp": 180.}
    p["configfile"]["settings"]["extruder_stepper belt"] = {}
    p["extruder1"] = {"target": 0., "temperature": 25.}
    return p


class OtherPrinters(unittest.TestCase):
    def test_every_call_answers(self):
        """The golden record's calls on printers without a bed, with two
        extruders, without either IFS object, or with no toolhead
        extruder: a Klipper error at most, never a Jinja failure"""
        import golden
        states = golden.printers()
        variants = {"no_bed": no_bed, "two": two_extruders,
                    "none_active": lambda: printer_with(
                        **{"toolhead|extruder": ""})}
        r = golden.Renderer()
        for section, name, params, pn in golden.all_cases():
            for vn, make in variants.items():
                p = make()
                # keep the call's own state where it differs from idle
                for k, v in states[pn].items():
                    if k not in ("heater_bed", "configfile", "toolhead"):
                        p[k] = v
                with self.subTest(macro=name, params=params, state=pn,
                                  printer=vn):
                    out = r(section, name, params, p)
                    self.assertNotIn("exception", out)

    def test_preheat_without_bed(self):
        run = render("KILN_PREHEAT", {"MATERIAL": "PLA", "WAIT": "1"},
                     no_bed())
        self.assertEqual(run.names(), ["M104", "RESPOND", "M109"])
        self.assertEqual(run.find("RESPOND")[0]["MSG"],
                         "Preheat: nozzle 210 C (PLA)")
        run = render("KILN_PREHEAT", {"NOZZLE": "200", "BED": "0"}, no_bed())
        self.assertEqual(run.names(), ["M104", "RESPOND"])
        run = render("KILN_PREHEAT", {"NOZZLE": "200"}, no_bed())
        self.assertEqual(run.find("M104"), [{"S": "200.0"}])
        for bed in ("60", "abc"):
            with self.assertRaises(ActionError) as cm:
                render("KILN_PREHEAT", {"NOZZLE": "200", "BED": bed},
                       no_bed())
            self.assertIn("no heated bed", str(cm.exception))

    def test_bed_jobs_without_bed(self):
        with self.assertRaises(ActionError) as cm:
            render("KILN_BED_SOAK_CALIBRATE", {"BED": "60"}, no_bed())
        self.assertIn("no heated bed", str(cm.exception))
        run = render("KILN_PID_TUNE", {"CONFIRM": "1"}, no_bed())
        self.assertEqual(run.find("SETUP_WIZARD_STEP"), [
            {"STEP": "pid", "HEATERS": "extruder", "WAIT": "1"}])
        for h in ("bed", "both"):
            with self.assertRaises(ActionError) as cm:
                render("KILN_PID_TUNE", {"HEATERS": h}, no_bed())
            self.assertIn("no heated bed", str(cm.exception))

    def test_active_extruder(self):
        # Its max_temp caps, its target feeds the purge
        with self.assertRaises(ActionError) as cm:
            render("KILN_PREHEAT", {"NOZZLE": "290", "BED": "60"},
                   two_extruders())
        self.assertIn("0 to 280", str(cm.exception))
        p = two_extruders()
        p["ifs"]["channel"] = 0
        p["extruder1"]["target"] = 240.
        run = render("KILN_PURGE", {}, p)
        self.assertEqual(run.find("M109"), [{"S": "240.0"}])
        with self.assertRaises(ActionError):
            render("KILN_IFS_LOAD", {"SLOT": "1", "TEMP": "290"},
                   two_extruders())
        run = render("KILN_IFS_LOAD", {"SLOT": "1", "TEMP": "290"},
                     two_extruders("extruder"))
        self.assertEqual(run.find("IFS_LOAD")[0]["TEMP"], "290")
        with self.assertRaises(ActionError) as cm:
            render("KILN_PURGE", {}, two_extruders("extruder7"))
        self.assertIn("no extruder (extruder7)", str(cm.exception))

    def test_cooldown_waits_for_every_extruder(self):
        def step(e0, e1):
            p = two_extruders()
            p["extruder"].update(e0)
            p["extruder1"].update(e1)
            return render("_KILN_MACRO_PACK_COOL_STEP", {}, p)
        run = step({"temperature": 45.}, {"temperature": 80.})
        self.assertEqual(run.names(), ["UPDATE_DELAYED_GCODE"])
        run = step({"temperature": 45.}, {"temperature": 40.})
        self.assertEqual(run.names(), ["M106", "RESPOND"])
        self.assertEqual(run.find("RESPOND")[0]["MSG"],
                         "Cooldown done: nozzle 45 C, part fan off")
        run = step({"temperature": 45.}, {"temperature": 80.,
                                          "target": 200.})
        self.assertIn("heating again", run.find("RESPOND")[0]["MSG"])
        # No extruder at all: nothing to wait for
        p = printer_with(**{"extruder": DELETE,
                            "configfile|settings|extruder": DELETE})
        run = render("_KILN_MACRO_PACK_COOL_STEP", {}, p)
        self.assertEqual(run.find("RESPOND")[0]["MSG"],
                         "Cooldown done: part fan off")


def creator_status():
    """printer.kiln_plugins on a printer other than the AD5X (plugin API
    1.22), from plugins_status(): notify on but not confirmed (it names no
    printer), power-relay off and made for the AD5X (root), lights needing
    a chamber light the printer lacks, zmod-compat made for any printer;
    the catalog's timelapse names no printer, webslicer is the AD5X's, nfc
    needs extra hardware"""
    st = plugins_status()
    st["api_version"] = "1.22"
    sort = {"group": "fits", "missing": [], "missing_choices": [],
            "reason": "", "pending": [], "uses_missing": []}
    for i in st["available"].values():
        i.update(dict(sort), devices=None, legacy=True, declared=False,
                 confirm="undeclared", confirmed=False, parts={},
                 blocked="")
    for e in st["catalog"].values():
        e.update(dict(sort), devices=None, hardware=None, parts=None,
                 declared=False, legacy=True)
    a = st["available"]
    a["notify"]["blocked"] = (
        "not confirmed for this printer: This plugin doesn't say it "
        "supports this printer. It may have been made for the AD5X. Check "
        "its pins and settings first. To run it anyway: ENABLE_PLUGIN "
        "NAME=notify FORCE=1")
    a["power-relay"].update(
        devices=["flashforge,ad5x"], declared=True, legacy=False,
        group="other", reason="device", confirm="other",
        blocked="not confirmed for this printer: Made for the AD5X. It may "
                "drive the wrong pins on this printer. To run it anyway: "
                "ENABLE_PLUGIN NAME=power-relay FORCE=1")
    a["future"].update(compatible=True, devices=["*"], declared=True,
                       confirm="", legacy=False)
    a["lights"] = dict(a["future"], description="Idle light",
                       version="0.3.0", community=False,
                       group="addable", missing=["light.chamber"],
                       missing_choices=[["light.chamber"]],
                       blocked="needs light.chamber; this printer has none")
    a["zmod-compat"].update(devices=["*"], declared=True, confirm="",
                            legacy=False)
    c = st["catalog"]
    c["webslicer"].update(devices=["flashforge,ad5x"], declared=True,
                          legacy=False, group="other", reason="device")
    c["nfc"] = dict(c["timelapse"], title="LaneTag NFC", description="Tags",
                    group="addable", missing=["nfc.reader"],
                    missing_choices=[["nfc.reader"]], declared=True,
                    legacy=False, devices=["*"])
    st["device"] = {"id": "creator5", "ad5x": False,
                    "compatible": ["flashforge,creator5"]}
    return st


def creator_printer(state_="standby"):
    p = printer_with(**{"print_stats|state": state_})
    p["kiln_plugins"] = creator_status()
    return p


class PluginRules122(unittest.TestCase):
    follow = Plugins.follow
    check_lines = Plugins.check_lines

    def page(self, params):
        d = Dialog(render("KILN_PLUGINS", params, creator_printer()))
        self.check_lines(d)
        return d

    def test_kiln_plugins_first(self):
        # Both there (an AD5X has the same object twice): kiln_plugins wins
        p = creator_printer()
        p["ad5x_plugins"] = plugins_status()
        self.assertIn("Plugin API 1.22", Dialog(render(
            "KILN_PLUGINS", {}, p)).texts[0])
        # Only the old name (Kiln OS before plugin API 1.20)
        self.assertIn("Plugin API 1.17", page().texts[0])

    def test_main_page_marks(self):
        d = self.page({})
        b = {x[1].split("=", 1)[1]: x for x in d.buttons}
        self.assertEqual(b["lights"][0], "lights 0.3.0 - off, blocked")
        self.assertEqual(b["lights"][2], "error")
        # update first; confirm doesn't fit after "on, update" (the page
        # shows it)
        self.assertEqual(b["notify"][0], "Notifications 1.4.2 - on, update")
        self.assertEqual(b["notify"][2], "warning")
        self.assertEqual(b["power-relay"][0],
                         "Power relay 0.2.0 - off, confirm")
        self.assertEqual(b["power-relay"][2], "warning")
        self.assertEqual(b["zmod-compat"][0], "zmod-compat 1.4.0 - on")

    def test_pages_show_group_and_blocked(self):
        d = self.page({"PLUGIN": "lights"})
        self.assertIn("Needs extra hardware: light.chamber.", d.texts)
        self.assertIn("Doesn't run on this printer: needs light.chamber, "
                      "this printer has none", d.texts)
        self.assertNotIn("Enable", d.labels())
        d = self.page({"PLUGIN": "power-relay"})
        self.assertIn("Made for the AD5X.", d.texts)
        self.assertTrue(any(t.startswith("Doesn't run on this printer: not "
                                         "confirmed") for t in d.texts))
        self.assertIn("Enable (needs root)", d.labels())
        d = self.page({"PLUGIN": "zmod-compat"})
        self.assertIn("Made for this printer.", d.texts)
        d = self.page({"PLUGIN": "notify"})
        self.assertIn("Doesn't say which printers it is for.", d.texts)
        self.assertEqual(d.labels()[:3], ["Update", "Run on this printer",
                                          "Disable"])

    def test_enable_needs_force(self):
        p = creator_printer()
        seen, run = self.follow({"ACTION": "enable",
                                 "PLUGIN": "power-relay"}, p)
        self.assertEqual(len(seen), 2)                  # warning, then root
        self.assertTrue(any(t.startswith("Made for the AD5X. It may drive "
                                         "the wrong pins") for t in
                            seen[0].texts), seen[0].texts)
        self.assertEqual(seen[0].footer[-1][0], "Enable anyway")
        self.assertEqual(run.cmds[1], ("ENABLE_PLUGIN", {
            "NAME": "power-relay", "ROOT": "1", "FORCE": "1"}))
        # On but skipped until confirmed: Run on this printer
        seen, run = self.follow({"ACTION": "enable", "PLUGIN": "notify"}, p)
        self.assertEqual(len(seen), 1)
        self.assertIn("It may have been made for the AD5X", " ".join(
            seen[0].texts))
        self.assertEqual(run.cmds[1], ("ENABLE_PLUGIN", {
            "NAME": "notify", "FORCE": "1"}))
        # CONFIRM=1 without FORCE=1 asks again instead of a refused command
        run = render("KILN_PLUGINS", {"ACTION": "enable", "PLUGIN": "notify",
                                      "CONFIRM": "1"}, p)
        self.assertNotIn("ENABLE_PLUGIN", run.names())
        # Confirmed already: no FORCE=1, and on is on
        p["kiln_plugins"]["available"]["notify"].update(confirmed=True,
                                                         blocked="")
        with self.assertRaises(ActionError) as cm:
            render("KILN_PLUGINS", {"ACTION": "enable", "PLUGIN": "notify"},
                   p)
        self.assertIn("is on already", str(cm.exception))
        self.assertIn("Confirmed for this printer.", " ".join(Dialog(render(
            "KILN_PLUGINS", {"PLUGIN": "notify"}, p)).texts))

    def test_blocked_by_hardware_refused(self):
        with self.assertRaises(ActionError) as cm:
            render("KILN_PLUGINS", {"ACTION": "enable", "PLUGIN": "lights",
                                    "CONFIRM": "1", "FORCE": "1"},
                   creator_printer())
        self.assertIn("needs light.chamber", str(cm.exception))

    def test_install_page(self):
        d = self.page({"PAGE": "install"})
        self.assertEqual([b[1] for b in d.buttons],
                         ["KILN_PLUGINS ACTION=install PLUGIN=timelapse"])
        self.assertIn("LaneTag NFC: needs extra hardware (nfc.reader)",
                      d.texts)
        self.assertIn("1 more are for other printers.", d.texts)
        self.assertIn("1 more need a newer Kiln OS.", d.texts)
        seen, run = self.follow({"ACTION": "install",
                                 "PLUGIN": "timelapse"}, creator_printer())
        self.assertEqual(seen[0].footer[-1][0], "Install anyway")
        self.assertEqual(run.cmds[1], ("INSTALL_PLUGIN", {
            "NAME": "timelapse", "ENABLE": "1", "FORCE": "1"}))
        for n, why in (("webslicer", "Made for the AD5X"),
                       ("nfc", "Needs extra hardware: nfc.reader")):
            with self.assertRaises(ActionError) as cm:
                render("KILN_PLUGINS", {"ACTION": "install", "PLUGIN": n},
                       creator_printer())
            self.assertIn(why, str(cm.exception))

    def test_every_button_works(self):
        for start in ({}, {"PAGE": "install"}, {"PLUGIN": "notify"},
                      {"PLUGIN": "power-relay"}, {"PLUGIN": "lights"},
                      {"PLUGIN": "zmod-compat"}, {"PLUGIN": "future"}):
            for b in self.page(start).all_buttons():
                with self.subTest(start=start, button=b[0]):
                    cmd, params = kmp.parse(b[1])
                    run = render(cmd, params, creator_printer())
                    self.assertTrue(run.lines)


def ad5x_status(**devices):
    """printer.kiln_plugins on the AD5X (plugin API 1.22, device.ad5x
    true): every catalog entry and installed plugin fits (the AD5X's
    groups), DEVICES gives catalog entries (and installed plugins) a
    devices list; spare is an installed plugin made for the Creator 5"""
    st = plugins_status()
    st["api_version"] = "1.22"
    sort = {"group": "fits", "missing": [], "missing_choices": [],
            "reason": "", "pending": [], "uses_missing": []}
    for i in st["available"].values():
        i.update(dict(sort), devices=None, legacy=True, declared=False,
                 confirm="", confirmed=False, parts={}, blocked="")
    for e in st["catalog"].values():
        e.update(dict(sort), devices=None, hardware=None, parts=None,
                 declared=False, legacy=True)
    st["available"]["spare"] = dict(
        st["available"]["notify"], description="Mine", version="0.1.0",
        update=False, devices=["flashforge,creator5"], declared=True,
        legacy=False, group="other", reason="device")
    for n, devs in devices.items():
        e = st["catalog"][n]
        e.update(devices=devs, declared=True, legacy=False)
        if devs and "*" not in devs and "flashforge,ad5x" not in devs:
            e.update(group="other", reason="device")
    st["device"] = {"id": "ad5x", "ad5x": True,
                    "compatible": ["flashforge,ad5x", "ingenic,x2600"]}
    return st


def ad5x_printer(**devices):
    p = printer_with(**{"print_stats|state": "standby"})
    p["kiln_plugins"] = ad5x_status(**devices)
    return p


class DevicesOnInstallPage(unittest.TestCase):
    """Install more leaves out the catalog plugins whose devices don't name
    this printer, on every printer, the AD5X too (owner 2026-12-11, as
    Kiln's devices_match: "*" or one of device.compatible)"""
    def install_page(self, p):
        d = Dialog(render("KILN_PLUGINS", {"PAGE": "install"}, p))
        return d, [b[1].split("PLUGIN=")[1] for b in d.buttons]

    def test_ad5x_creator5_only_hidden(self):
        p = ad5x_printer(timelapse=["flashforge,creator5"])
        d, offered = self.install_page(p)
        self.assertEqual(offered, ["webslicer"])
        self.assertFalse(any(t.startswith("Timelapse") for t in d.texts))
        self.assertIn("1 more are for other printers.", d.texts)
        for params in ({"ACTION": "install", "PLUGIN": "timelapse"},
                       {"ACTION": "install", "PLUGIN": "timelapse",
                        "CONFIRM": "1"}):
            with self.assertRaises(ActionError) as cm:
                render("KILN_PLUGINS", params, p)
            self.assertEqual(str(cm.exception),
                             "KILN_PLUGINS: timelapse is not for this "
                             "printer: Made for the Creator 5.")
        # By its devices, not the group: a status that says fits
        p["kiln_plugins"]["catalog"]["timelapse"].update(group="fits",
                                                         reason="")
        self.assertEqual(self.install_page(p)[1], ["webslicer"])
        # A Kiln OS with no device in the status is the AD5X
        del p["kiln_plugins"]["device"]
        self.assertEqual(self.install_page(p)[1], ["webslicer"])

    def test_ad5x_any_printer_shown(self):
        p = ad5x_printer(timelapse=["*"],
                         webslicer=["flashforge,creator5", "*"])
        d, offered = self.install_page(p)
        self.assertEqual(offered, ["timelapse", "webslicer"])
        self.assertNotIn("1 more are for other printers.", d.texts)
        run = render("KILN_PLUGINS", {"ACTION": "install",
                                      "PLUGIN": "timelapse", "CONFIRM": "1"},
                     p)
        self.assertEqual(run.cmds[1], ("INSTALL_PLUGIN", {
            "NAME": "timelapse", "ENABLE": "1"}))

    def test_ad5x_own_name_and_compatible_shown(self):
        # Any of the printer's compatible names counts
        p = ad5x_printer(timelapse=["flashforge,ad5x"],
                         webslicer=["ingenic,x2600", "flashforge,creator5"])
        self.assertEqual(self.install_page(p)[1],
                         ["timelapse", "webslicer"])

    def test_ad5x_no_devices_shown(self):
        p = ad5x_printer()
        d, offered = self.install_page(p)
        self.assertEqual(offered, ["timelapse", "webslicer"])
        self.assertNotIn("1 more are for other printers.", d.texts)
        # An empty list names no printer: not offered
        p = ad5x_printer(timelapse=[])
        self.assertEqual(self.install_page(p)[1], ["webslicer"])

    def test_ad5x_installed_not_hidden(self):
        p = ad5x_printer(timelapse=["flashforge,creator5"])
        d = Dialog(render("KILN_PLUGINS", {}, p))
        self.assertIn("KILN_PLUGINS PLUGIN=spare", [b[1] for b in d.buttons])
        d = Dialog(render("KILN_PLUGINS", {"PLUGIN": "spare"}, p))
        self.assertIn("Enable", d.labels())
        self.assertIn("Remove", d.labels())

    def test_creator5_ad5x_only_hidden(self):
        p = creator_printer()
        cat = p["kiln_plugins"]["catalog"]
        self.assertEqual(cat["webslicer"]["devices"], ["flashforge,ad5x"])
        d, offered = self.install_page(p)
        self.assertNotIn("webslicer", offered)
        self.assertIn("1 more are for other printers.", d.texts)
        # By its devices, also where the group would let it through
        cat["webslicer"].update(group="fits", reason="")
        self.assertNotIn("webslicer", self.install_page(p)[1])
        with self.assertRaises(ActionError) as cm:
            render("KILN_PLUGINS", {"ACTION": "install",
                                    "PLUGIN": "webslicer"}, p)
        self.assertIn("Made for the AD5X", str(cm.exception))


if __name__ == "__main__":
    unittest.main(verbosity=1)
