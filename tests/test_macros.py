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
        self.assertEqual(render("KILN_IFS_FIND_SLOT", {"SLOT": "2"}).find(
            "IFS_FIND_HEAD_SLOT"), [{"HOME": "1", "SLOT": "2"}])
        with self.assertRaises(ActionError):
            render("KILN_IFS_TOOL_MAP", {"MODE": "auto"})
        with self.assertRaises(ActionError):
            render("KILN_IFS_REFILL", {"MATCH": "close"})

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


if __name__ == "__main__":
    unittest.main(verbosity=1)
