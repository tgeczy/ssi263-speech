"""The Windows emulator's "Back to the factory state" after a unit failed to start (issue #38).

The app remembered a unit as its own only once it had started.  If the unit chosen at start (or switched to) failed --
its firmware missing, its saved memory damaged -- the app still held the one before (the English Braille Lite at
start), and Back to the factory state, the natural remedy, erased THAT unit's memory and its firmware update, started
it, and left the failed one as it was.  Its question named no unit, and the title stayed "Starting".

The real program, a private copy in a scratch folder (its own blazie_emu.ini beside it, its own APPDATA: nothing of
yours is read or written), driven by window messages only -- no keystrokes -- and neither seen nor heard: on a
desktop of the tests' own (tools/hidden_desktop.py), silence to the sound card, and its message boxes written to a
file and answered there instead of shown (main_win.c's BLAZIE_EMU_TESTS: a box dings, and nobody could answer one):
  failed      chosen at start: the Spanish unit, its memory damaged; the English one's saved memory good.  It does not
              start (its message is answered OK), and the title no longer says "Starting"
  question    Back to the factory state names the unit it will put back: the Spanish one
  kept        answered Yes: the English unit's memory is as it was, byte for byte
  reset       the Spanish unit now runs from its factory state, and is the one the settings name
  messages    the program said those two things and nothing else: a message nobody expected is a failure, not a
              line to read past
  unheard     the unit ran and spoke, and the program played nothing: the card open, Windows' meter for it at 0
              throughout (tools/sound_watch.py)

    python test_win_factory.py <blazie_emu.exe> <firmware folder: BL2ENG.BNS, bl2_2003_warm.state, BL2SPA.BNS,
                                bl2spa_fresh.state>                      exit 1 on any failure; Windows only
    EMU_FACTORY_BREAK=1   the app keeps the unit before as its own after a failed start   -- must fail: question,
                                                                                             kept, reset
    BLAZIE_EMU_TESTS_BREAK=box     the program has one more thing to say, at its start    -- must fail: messages
    BLAZIE_EMU_TESTS_BREAK=sound   the unit's sound goes to the card after all, one step either way (88 dB down:
                                   the meter reads it, nobody hears it)                   -- must fail: unheard
"""
import ctypes
import ctypes.wintypes as wt
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import hidden_desktop  # noqa: E402
from sound_watch import Watch  # noqa: E402

ID_FACTORY = 108                      # main_win.c: ID_EN = 100 ... ID_IT, ID_FACTORY
WM_COMMAND, WM_CLOSE = 0x0111, 0x0010
u32 = ctypes.windll.user32
EnumProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
bad = 0


def check(name, ok, detail):
    global bad
    print("%-4s %-9s %s" % ("ok" if ok else "FAIL", name, detail))
    bad += not ok


def windows_of(pid):
    out = []

    def each(h, _l):
        p = wt.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and u32.IsWindowVisible(h):
            out.append(h)
        return True
    u32.EnumWindows(EnumProc(each), 0)
    return out


def text(h):
    n = u32.GetWindowTextLengthW(h)
    b = ctypes.create_unicode_buffer(n + 1)
    u32.GetWindowTextW(h, b, n + 1)
    return b.value


def class_of(h):
    b = ctypes.create_unicode_buffer(64)
    u32.GetClassNameW(h, b, 64)
    return b.value


def main_window(pid, timeout=20.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        for h in windows_of(pid):
            if class_of(h) == "BlazieEmulator":
                return h
        time.sleep(0.1)
    return None


class Messages:
    """What the program had to say: the file it writes its message boxes to in place of showing them
    (BLAZIE_EMU_TESTS), each a line of its answer, its title and its text."""

    def __init__(self, path):
        self.path = path

    def all(self):
        try:
            with open(self.path, encoding="mbcs", errors="replace") as f:
                return [tuple((ln.rstrip("\n").split("\t") + ["", ""])[:3]) for ln in f if ln.strip()]
        except OSError:
            return []

    def wait(self, says, timeout=20.0):
        """the text of the message that has `says`, or None when none came in time"""
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            for _answer, _title, said in self.all():
                if says in said:
                    return said
            time.sleep(0.05)
        return None

    def others(self, *expected):
        """every message with none of `expected` in it, as "answer: text" """
        return ["%s: %s" % (a, said) for a, _t, said in self.all() if not any(e in said for e in expected)]


def start(exe, messages, env, yes=""):
    """the program started for a test: its messages to that file, its sound silence"""
    env = dict(env, BLAZIE_EMU_TESTS=messages.path, BLAZIE_EMU_TESTS_YES=yes)
    return subprocess.Popen([exe], env=env)


def main():
    code = hidden_desktop.quiet_start()
    if code is not None:
        return code
    exe, fw = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    tmp = tempfile.mkdtemp(prefix="emu_fr_test_")
    proc = None
    try:
        app = os.path.join(tmp, "app")
        os.makedirs(app)
        shutil.copy(exe, app)
        with open(os.path.join(app, "blazie_emu.ini"), "w") as f:
            f.write("[unit]\nkind=spanish\nfirmware_dir=%s\n" % fw)
        saves = os.path.join(tmp, "appdata", "ssi263-speech", "blazie-emu")
        os.makedirs(saves)
        shutil.copy(os.path.join(fw, "bl2_2003_warm.state"), os.path.join(saves, "english.state"))
        english = open(os.path.join(saves, "english.state"), "rb").read()
        with open(os.path.join(saves, "spanish.state"), "wb") as f:
            f.write(b"\x55" * 100)                           # damaged: no state is 100 bytes
        said = Messages(os.path.join(tmp, "messages.txt"))
        failed_says, question_says = "Could not start the Braille Lite 2000 (Spanish)", "as it left the factory"
        proc = start(os.path.join(app, "blazie_emu.exe"), said, dict(os.environ, APPDATA=os.path.join(tmp, "appdata")),
                     yes=question_says)
        ears = Watch(who=lambda: {proc.pid: "the program"}).start()
        msg = said.wait(failed_says)
        w = main_window(proc.pid)
        time.sleep(1.0)
        title = text(w) if w else ""
        check("failed", msg is not None and w is not None and "Starting" not in title,
              "the damaged Spanish unit: %s; the title then %r" % ("its message shown" if msg else "NO such message",
                                                                   title))
        u32.PostMessageW(w, WM_COMMAND, ID_FACTORY, 0)
        msg = said.wait(question_says)
        check("question", msg is not None and "Spanish" in msg, "Back to the factory state asks: %r" % (msg or "")[:140])
        time.sleep(4.0)                                      # the factory state started, its greeting said
        u32.PostMessageW(w, WM_CLOSE, 0, 0)
        proc.wait(timeout=20)
        heard = ears.stop()
        proc = None
        path = os.path.join(saves, "english.state")
        kept = os.path.isfile(path) and open(path, "rb").read() == english
        check("kept", kept, "the English unit's memory: %s" % ("as it was" if kept else "GONE" if not os.path.isfile(path)
                                                               else "CHANGED"))
        ini = open(os.path.join(app, "blazie_emu.ini")).read()
        sp = os.path.join(saves, "spanish.state")
        spanish_ok = os.path.isfile(sp) and os.path.getsize(sp) > 100000
        check("reset", spanish_ok and "kind=spanish" in ini, "the Spanish unit's memory after: %s; the settings name %s" % (
            "%d bytes" % os.path.getsize(sp) if os.path.isfile(sp) else "none",
            [ln for ln in ini.splitlines() if ln.startswith("kind=")]))
        others = said.others(failed_says, question_says)
        check("messages", not others, "besides those two the program said %s" % (
            "nothing" if not others else "%d more: %s" % (len(others), " | ".join(repr(o[:100]) for o in others))))
        loudest = max([peak for _name, peak in heard.values()] or [0.0])
        check("unheard", bool(heard) and loudest == 0, "the program through the sound card: %s" % (
            "NEVER OPENED it (%s)" % (ears.error or "%d readings" % ears.readings) if not heard else
            "open, loudest %.5f of 1 in %d readings%s" % (loudest, ears.readings, "" if not loudest else ": HEARD")))
    finally:
        if proc is not None:
            proc.kill()
        shutil.rmtree(tmp, ignore_errors=True)
    print("factory after a failed start: %s" % ("%d FAILED" % bad if bad else "all ok"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
