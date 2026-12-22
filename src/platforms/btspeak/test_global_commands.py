"""The BT Speak's global commands with dot 7 or 8 passed on to BRLTTY while the unit has the keyboard.

    python3 test_global_commands.py            every check (unittest)
    BLAZIE_BT_GLOBALS_BREAK=1 python3 test_global_commands.py --control
                                               the control: the capture passes nothing on, as before this change,
                                               so the checks that a global command reaches BRLTTY must fail and
                                               the rest pass
    BLAZIE_BT_CONSOLE_BREAK=1 python3 test_global_commands.py --control
                                               the control: the console in front never looked at, as before, so the
                                               check that another console in front gives the keyboard up must fail
    BLAZIE_BT_HOME_BREAK=1 python3 test_global_commands.py --control
                                               the control: a take that does not wait for the unit's console, as
                                               before, so the check that the menu closed on another console waits
                                               must fail, and only it
"""

import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import frontend
from frontend import capture, wait_for_console
from global_commands import TABLE, global_chords
from keymap import DEEP_ESCAPE, DOT7, DOT8, MENU, SPACE, ChordKeyboard
from test_frontend import FrontendTests, chord_events, keyboard

# letters as dot-combinations.kti assigns them
T = 0x1E  # dots 2 3 4 5
D = 0x19  # dots 1 4 5
C = 0x09  # dots 1 4
ST = 0x0C  # dots 3 4
FOR = 0x3F  # dots 1-6
TIME = SPACE | T | DOT8
DATE = SPACE | D | DOT8

# The same tables as test_btkb.c's, letter for letter: the C reader and this one must agree on them.
PROLOGUE = r"""include letters.kti

assignGlobal chord Space+
assign toggleOn Dot8

bind Dot7+Dot8 MUTE
run \{chord}\{h} /bin/help
run \{chord}\{t}+Dot8 /bin/say-time # the time
run \{chord}\{d}+\{toggleOn} /bin/say-date
run \{chord}Dot2+Dot3+Dot6+dot7 /bin/slower
#run \{chord}\{t}+Dot7 /bin/commented
run \{chord}\{m}+Dot7 /bin/menu-gesture
run \{chord}\{z}+Dot7 /bin/deep-escape
run \{t}+Dot8 /bin/no-space
run \{chord}\{nope}+Dot8 /bin/unknown-name
run R3+\{chord}Dot7 /bin/panel-key
include menu.kti
run \{chord}\{t}+Dot7+\{toggleOn} /bin/after-the-include
"""
LETTERS = ("assignGlobal d Dot1+Dot4+Dot5\nassignGlobal h Dot1+Dot2+Dot5\nassignGlobal m Dot1+Dot3+Dot4\n"
           "assignGlobal t Dot2+Dot3+Dot4+Dot5\nassignGlobal z Dot1+Dot3+Dot5+Dot6\n")
MENU_TABLE = "context menu\nrun \\{chord}\\{d}+Dot7 /bin/in-the-menu-context\n"
FROM_TABLES = {TIME, DATE, SPACE | 0x26 | DOT7, SPACE | T | DOT7 | DOT8}


def tables(directory: str) -> Path:
    folder = Path(directory)
    (folder / "letters.kti").write_text(LETTERS)
    (folder / "menu.kti").write_text(MENU_TABLE)
    (folder / "prologue.kti").write_text(PROLOGUE)
    return folder / "prologue.kti"


class TableTests(unittest.TestCase):
    def test_the_run_chords_with_space_and_dot_7_or_8_in_the_default_context(self):
        # Help (dots 1-6) stays the unit's; MUTE is a bind; the menu context's run is not global; M- and Z-chord
        # with dot 7 are the emulator's; no space, an unknown name, a panel key: none passed
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(global_chords(tables(tmp)), FROM_TABLES)

    def test_the_c_reader_finds_the_same_chords(self):
        # btkb_linux.c's reader, for the native route: the same table read the same way, the device's own included
        exe = Path(__file__).resolve().parents[3] / "build" / "linux" / "test_btkb"
        if not exe.is_file():
            self.skipTest("not built: " + str(exe))
        with tempfile.TemporaryDirectory() as tmp:
            for table in (tables(tmp),) + ((TABLE,) if TABLE.is_file() else ()):
                with self.subTest(str(table)):
                    out = subprocess.run([str(exe), "--globals", str(table)], capture_output=True, text=True,
                                         check=True, timeout=10).stdout.split()
                    self.assertEqual({int(chord, 16) for chord in out}, global_chords(table))
                    self.assertEqual(len(out), len(set(out)))

    def test_no_table_passes_nothing(self):
        self.assertEqual(global_chords(Path("/nonexistent/prologue.kti")), frozenset())

    def test_the_devices_own_table_has_the_time_date_battery_and_modes(self):
        if not TABLE.is_file():
            self.skipTest("not a BT Speak or BT Braille: no " + str(TABLE))
        chords = global_chords()
        for name, chord in (("time", TIME), ("date", DATE), ("battery", SPACE | ST | DOT8),
                            ("Blazie mode", SPACE | FOR | DOT7), ("desktop mode", SPACE | FOR | DOT8)):
            with self.subTest(name):
                self.assertIn(chord, chords)
        self.assertFalse({MENU, DEEP_ESCAPE} & chords)
        self.assertFalse(any(not chord & SPACE or not chord & (DOT7 | DOT8) for chord in chords))


class KeyboardTests(unittest.TestCase):
    KEYS = {bit: bit for bit in [1 << n for n in range(10)]}

    def gesture(self, bits: int, chords=frozenset({TIME, DATE, MENU, DEEP_ESCAPE}), reverse=False) -> list:
        keyboard = ChordKeyboard(self.KEYS, chords)
        keys = [bit for bit in self.KEYS if bits & bit]
        order = list(reversed(keys)) if reverse else keys
        return [keyboard.feed(key, True) for key in order] + [keyboard.feed(key, False) for key in keys]

    def test_a_global_command_is_brlttys_when_its_last_key_is_up(self):
        for reverse in (False, True):
            actions = self.gesture(TIME, reverse=reverse)
            self.assertEqual([a.brltty for a in actions if a.brltty], [TIME])
            self.assertEqual(actions[-1].brltty, TIME)
            # keys down before dot 8 are held for the unit (its restart gestures), let go when dot 8 joins
            self.assertEqual(actions[-1].held, 0)
            self.assertFalse(any(a.chord or a.menu or a.deep_escape for a in actions))

    def test_the_menu_and_deep_escape_stay_the_emulators_even_if_a_table_names_them(self):
        self.assertTrue(self.gesture(MENU)[-1].menu)
        self.assertTrue(self.gesture(DEEP_ESCAPE)[-1].deep_escape)
        self.assertFalse(any(a.brltty for a in self.gesture(MENU) + self.gesture(DEEP_ESCAPE)))

    def test_other_dot_7_and_8_chords_and_six_dot_chords_are_not_passed(self):
        for bits in (SPACE | C | DOT8, DOT7, DOT8, DOT7 | DOT8, T | DOT8, SPACE | T, SPACE | D):
            with self.subTest(bits=hex(bits)):
                self.assertFalse(any(a.brltty for a in self.gesture(bits)))


class CaptureTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name, value in (("global_commands.TABLE", tables(folder.name)),
                            ("panning.TABLES", (Path(folder.name) / "none.kti",))):
            replaced = patch(name, value)
            replaced.start()
            self.addCleanup(replaced.stop)
        if os.environ.get("BLAZIE_BT_GLOBALS_BREAK"):
            # Test-only control: the capture passes nothing on, as before; never a switch in the shipped frontend.
            replaced = patch("frontend.global_chords", return_value=frozenset())
            replaced.start()
            self.addCleanup(replaced.stop)

    def capture(self, events, inject=True):
        kb, conn = keyboard(events + chord_events(MENU))
        conn.injected = []
        if inject:
            def inject_chord(bitmask):
                self.assertEqual(conn.reads, conn.acks)  # the last key answered first: the server waits for it
                conn.injected.append(bitmask)
            conn.inject_chord = inject_chord
        output, peer = socket.socketpair()
        self.addCleanup(output.close)
        self.addCleanup(peer.close)
        commands = []
        self.assertEqual(capture(SimpleNamespace(output=output, send=commands.append), kb), "menu")
        return conn, [c for c in commands if c.split()[-1] != "0"]

    def test_the_time_and_date_reach_brltty_and_never_the_unit(self):
        conn, unit = self.capture(chord_events(TIME) + chord_events(DATE))
        self.assertEqual(conn.injected, [TIME, DATE])
        self.assertEqual(unit, [])

    def test_six_dot_chords_stay_the_units_and_others_with_dot_8_go_nowhere(self):
        conn, unit = self.capture(chord_events(SPACE | T) + chord_events(SPACE | C | DOT8) + chord_events(DOT8))
        self.assertEqual(conn.injected, [])
        self.assertEqual(unit, ["KEY 0 94"])  # Space and T: the unit's bits 6 and 1-6

    def test_a_keyboard_that_cannot_pass_keys_on_swallows_them_as_before(self):
        # the older keypad's bridge (legacy_keyboard.py) has no inject_chord
        conn, unit = self.capture(chord_events(TIME), inject=False)
        self.assertEqual(unit, [])
        self.assertFalse(hasattr(conn, "inject_chord"))


class Events:
    """chord_events' presses, the console in front switched to tty2 after `switch_after` of them (and a moment let
    pass, for the capture's look at it)."""
    def __init__(self, events, switch_after, console: Path):
        self.events, self.switch_after, self.console = events, switch_after, console

    def __len__(self):
        return len(self.events)

    def __iter__(self):
        for n, event in enumerate(self.events):
            if n == self.switch_after:
                self.console.write_text("tty2\n")
                time.sleep(0.15)
            yield event


class ConsoleTests(unittest.TestCase):
    """The keyboard is the unit's only while its console is in front: a global command's program on another console,
    another session."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.console = Path(folder.name) / "active"
        self.console.write_text("tty1\n")
        for name, value in (("frontend.CONSOLE", self.console), ("global_commands.TABLE", tables(folder.name)),
                            ("panning.TABLES", (Path(folder.name) / "none.kti",))):
            replaced = patch(name, value)
            replaced.start()
            self.addCleanup(replaced.stop)
        if os.environ.get("BLAZIE_BT_CONSOLE_BREAK"):
            # Test-only control: the console in front never looked at, as before; never a switch in the frontend.
            replaced = patch("frontend.active_console", return_value=0)
            replaced.start()
            self.addCleanup(replaced.stop)
        if os.environ.get("BLAZIE_BT_HOME_BREAK"):
            # Test-only control: a take that does not wait for the unit's console, as before.
            replaced = patch("frontend.wait_for_console")
            replaced.start()
            self.addCleanup(replaced.stop)

    def test_another_console_in_front_gives_the_keyboard_up_once_no_key_is_held(self):
        presses = chord_events(TIME) + chord_events(SPACE | T) + chord_events(MENU)
        # switched while Space and T are down: the chord finishes for the unit, then the keyboard is let go
        kb, conn = keyboard(Events(presses, len(chord_events(TIME)) + 1, self.console))
        conn.injected = []
        conn.inject_chord = conn.injected.append
        output, peer = socket.socketpair()
        self.addCleanup(output.close)
        self.addCleanup(peer.close)
        commands = []
        action = capture(SimpleNamespace(output=output, send=commands.append), kb, console=1)
        self.assertEqual(action, "away")
        self.assertTrue(conn.closed)
        self.assertEqual(conn.injected, [TIME])
        self.assertEqual([c for c in commands if c.split()[-1] != "0"], ["KEY 0 94"])
        self.assertLess(conn.reads, len(presses))  # the menu chord was never read: BRLTTY's by then

    def test_the_same_console_in_front_or_none_known_keeps_the_keyboard(self):
        for console in (1, 0):
            kb, conn = keyboard(chord_events(MENU))
            output, peer = socket.socketpair()
            self.addCleanup(output.close)
            self.addCleanup(peer.close)
            self.assertEqual(capture(SimpleNamespace(output=output, send=lambda c: None), kb, console=console), "menu")

    def test_the_units_console_is_its_own_terminals_else_the_one_in_front(self):
        for terminal, want in (("/dev/tty3", 3), ("/dev/pts/2", 1), (OSError(), 1)):
            with patch("frontend.os.ttyname", side_effect=[terminal]):
                self.assertEqual(frontend.home_console(), want, terminal)

    def test_the_menu_closed_on_another_console_waits_for_the_units(self):
        # Another session comes in front while the menu is open; the unit's console is in front again 0.3 s later.
        # The keyboard is taken for the unit's console each time, and only once that console is in front: read again
        # at the take, as at first, the console in front then would have been taken for the unit's.
        takes = []

        def take(worker, kb, display=None, *, tns=False, console=0):
            takes.append((console, frontend.active_console()))
            return "menu"

        def menu(*args, **kwargs):
            if len(takes) > 1:
                return "quit"
            self.console.write_text("tty2\n")
            back = threading.Timer(0.3, self.console.write_text, ("tty1\n",))
            back.start()
            self.addCleanup(back.join)
            return "resume"

        FrontendTests.setUp(self)  # main() as test_frontend.py runs it: its catalog of units, never the backend's
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("backend", "BL2ENG.BNS", "bl2_2003_warm.state"):
                (root / name).touch()
            unit = SimpleNamespace(braille=bytes(18), saved=root / "english.state", request=lambda cmd, reply: None,
                                   close=lambda: None, abort=lambda: None)
            with patch("frontend.os.ttyname", side_effect=OSError):
                FrontendTests.run_main(self, root, [unit], menu, capture=take)
        self.assertEqual(takes, [(1, 1), (1, 1)])

    def test_waiting_ends_when_the_units_console_is_in_front_again(self):
        self.console.write_text("tty2\n")
        back = threading.Timer(0.3, self.console.write_text, ("tty1\n",))
        back.start()
        started = time.monotonic()
        wait_for_console(1)
        waited = time.monotonic() - started
        back.join()
        self.assertGreaterEqual(waited, 0.25)
        self.assertEqual(frontend.active_console(), 1)


def control_main() -> int:
    """One line per check, for tools/linux_tests.sh's control patterns."""
    class Result(unittest.TestResult):
        def addSuccess(self, test):
            super().addSuccess(test)
            print("ok " + test._testMethodName)

        def addFailure(self, test, error):
            super().addFailure(test, error)
            print("FAIL " + test._testMethodName + ": " + str(error[1]).splitlines()[0])

        def addError(self, test, error):
            super().addError(test, error)
            print(self.errors[-1][1])

        def addSkip(self, test, reason):
            super().addSkip(test, reason)
            print("skip " + test._testMethodName + ": " + reason)

    result = Result()
    loader = unittest.defaultTestLoader
    cases = (TableTests, KeyboardTests, CaptureTests, ConsoleTests)
    unittest.TestSuite(loader.loadTestsFromTestCase(case) for case in cases).run(result)
    failures = len(result.failures) + len(result.errors)
    print("global commands: {0} of {1} FAILED".format(failures, result.testsRun) if failures
          else "global commands: all passed")
    return int(not result.wasSuccessful())


if __name__ == "__main__":
    if sys.argv[1:] == ["--control"]:
        raise SystemExit(control_main())
    unittest.main()
