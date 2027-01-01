"""The Braille Lite's "Lift line starts" on the attached phone: a text moved to is lifted, one the system queued is not.

Moving through a home screen's icons ("clock", "camera", ...) the lift came and went with no pattern a listener could
find.  Two things, each enough:
- The unit lifts a line after a cancel, or one spoken half a second after the last one's audio (bl_voice.h).  But
  Android tells an engine of a stop only while it is still rendering, and an icon's name is rendered whole before it
  is heard: no stop ever reached the unit, and the lift was left to the half second -- the listener's pace.  The
  service now tells the unit outright which requests are lifted, by when each comes (LineLift.kt; ssa_engine.h
  ssa_fresh).
- With "Run the unit ahead" on, a lift asked for was spent on the unit's last writes for the text before, in the
  silence between the two (bl_host.c's lift_next; src/csrc/blazie/test_line_lift.c's ahead_pause): only the voice's
  first text was lifted.

Android's own TextToSpeech client, bound to this engine by package name (the system's default engine is left alone),
renders to files, never aloud (TtsSelfTest's lift), each in a start of the app of its own, so each "camera" follows
the same "clock" on a unit just started.  With the setting at Predictive, once with run ahead off and once on:
  service   "camera" queued behind "clock" by the system is taken for flat, both times (a, c), and one sent 250 ms
            after "clock" was done, as when the listener moves on, for lifted (b)
  queued    the queued "camera" is the same both times, sample for sample: what not lifted is
  moved     the "camera" moved to is not that: lifted
Then the other choices, run ahead off:
  switch    0.9.6's switch, stored on: read as Predictive (the moved "camera" lifted, the same samples as b)
  always    Always: the queued "camera" lifted too
  off       Off: the moved "camera" not lifted (the same samples as Off's queued one)
A continuous read's pieces come one by one as the last is heard: that is LineLiftTest.kt's, on timings measured with a
screen reader.

    python test_device_lift.py            (a debug build installed, the English Braille Lite's firmware imported;
                                          ANDROID_SERIAL picks the device)
    python test_device_lift.py --control  the screen's test hook --ez liftbreak true (the unit told nothing of a
                                          request, as it was): must FAIL service and moved both times, and switch
                                          and always

The voice and the settings the device had are put back afterwards.
"""
import argparse
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_device_service as D  # noqa: E402  (adb, the settings' hooks)

PKG = D.PKG
ACT = PKG + "/.SettingsActivity"
GAP_MS = 250
OFF, PREDICTIVE, ALWAYS, OLD_SWITCH_ON = 0, 1, 2, 11      # --ei setlinelift (SettingsActivity.kt)


def saved_lift():
    """What the device holds now, as --ei setlinelift takes it: 0-2, 10 or 11 for 0.9.6's switch, -1 when never set."""
    r = D.adb("shell", "run-as", PKG, "cat", D.PREFS)
    m = re.search(rb'<boolean name="line_lift" value="(true|false)"', r.stdout or b"")
    if m:
        return 10 + int(m.group(1) == b"true")
    m = re.search(rb'<int name="line_lift" value="(\d+)"', r.stdout or b"")
    return int(m.group(1)) if m else -1


def set_lift(v):
    D.adb("shell", "am", "force-stop", PKG, check=True)
    D.adb("shell", "am", "start", "-W", "-n", ACT, "--ei", "setlinelift", str(v), check=True)
    time.sleep(1.0)


def camera(gap, control):
    """"clock", then "camera" queued behind it (gap -1) or sent gap ms after it was done, in a fresh start of the app:
    "camera"'s samples and how the service took it ("lifted", "flat", or "untold" under the control); None, None when
    the start did not finish (the log's tail is printed)"""
    D.adb("shell", "am", "force-stop", PKG, check=True)
    D.adb("shell", "run-as", PKG, "rm", "-f", "files/lift.wav")
    D.adb("logcat", "-c")
    D.adb("shell", "am", "start", "-n", ACT, "--ez", "ttstest", "true", "--ei", "lift", str(gap),
          *(["--ez", "liftbreak", "true"] if control else []), check=True)
    log = ""
    for _ in range(40):
        time.sleep(0.5)
        log = D.adb("logcat", "-d", "-v", "brief", "-s", "SsiTts:I", "SsiSelfTest:I").stdout.decode("utf-8", "replace")
        if "done: lift\n" in log.replace("\r", ""):
            break
    time.sleep(0.5)
    said = re.findall(r"SsiTts.*?: \d+ samples at \d+ Hz, stopped=(?:true|false).*?, (lifted|flat|untold) \(", log)
    r = D.adb("exec-out", "run-as", PKG, "cat", "files/lift.wav")
    if len(said) != 2 or r.returncode != 0 or len(r.stdout) <= 44:
        print(log[-2000:])
        print("FAIL service  a start did not finish: %d of its 2 requests logged (is the debug build installed, and "
              "the English Braille Lite's firmware imported?)" % len(said))
        return None, None
    return r.stdout[44:], said[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--control", action="store_true")
    a = ap.parse_args()
    voice, lift, ahead = D.saved_voice(), saved_lift(), D.saved_run_ahead()
    bad = 0

    def check(name, ok, detail):
        nonlocal bad
        print("%-4s %-8s %s" % ("ok" if ok else "FAIL", name, detail))
        bad += not ok

    try:
        D.set_voice(D.VOICE["braillelite"])
        flat = moved = None
        for run_ahead in (0, 1):
            D.set_run_ahead(run_ahead)
            set_lift(PREDICTIVE)
            how = "run ahead %s" % ("on" if run_ahead else "off")
            got = [camera(gap, a.control) for gap in (-1, GAP_MS, -1)]
            if any(pcm is None for pcm, _kind in got):
                bad += 1
                break
            (pa, ka), (pb, kb), (pc, kc) = got
            check("service", (ka, kb, kc) == ("flat", "lifted", "flat"),
                  "%s: \"camera\" queued, moved to, queued: taken as %s, %s, %s" % (how, ka, kb, kc))
            check("queued", pa == pc, "%s: \"camera\" queued behind \"clock\", twice: %s (%d and %d samples)" % (
                how, "the same" if pa == pc else "NOT the same", len(pa) // 2, len(pc) // 2))
            check("moved", pb != pa, "%s: \"camera\" %d ms after \"clock\" was done: %s" % (
                how, GAP_MS, "not as the queued one: lifted" if pb != pa else "AS the queued one: not lifted"))
            if not run_ahead:
                flat, moved = pa, pb
        if flat is not None:
            D.set_run_ahead(0)
            set_lift(OLD_SWITCH_ON)
            pcm, kind = camera(GAP_MS, a.control)
            check("switch", pcm is not None and kind == "lifted" and pcm == moved,
                  "0.9.6's switch, stored on: the moved \"camera\" taken as %s, %s" % (
                      kind, "as Predictive's" if pcm == moved else "NOT as Predictive's"))
            set_lift(ALWAYS)
            pcm, kind = camera(-1, a.control)
            check("always", pcm is not None and kind == "lifted" and pcm != flat,
                  "Always: the queued \"camera\" taken as %s, %s" % (
                      kind, "lifted" if pcm != flat else "the flat one's samples"))
            set_lift(OFF)                       # ("clock" is not lifted either now: Off's own queued one to compare)
            pcm, kind = camera(GAP_MS, a.control)
            queued, _kind = camera(-1, a.control)
            check("off", pcm is not None and pcm == queued,
                  "Off: the moved \"camera\" %s" % ("as the queued one: not lifted" if pcm == queued else
                                                  "NOT as the queued one"))
    finally:
        D.set_run_ahead(ahead)
        set_lift(lift)
        D.set_voice(voice)
        D.adb("shell", "am", "force-stop", PKG)
    print("lift on the phone: %s" % ("%d FAILED" % bad if bad else "all ok"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
