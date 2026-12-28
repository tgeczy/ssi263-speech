"""The Braille Lite's "Lift line starts" on the attached phone: a word moved to is lifted, whatever the listener's pace.

Moving through a home screen's icons ("clock", "camera", ...) the lift came and went with no pattern a listener could
find.  Two things, each enough:
- The unit lifts a line after a cancel, or one spoken half a second after the last one's audio (bl_voice.h).  But
  Android tells an engine of a stop only while it is still rendering, and an icon's name is rendered whole before it
  is heard: no stop ever reached the unit, and the lift was left to the half second -- the listener's pace.  The
  service now says which requests were not queued behind the last one (RequestOrder.kt: a queued one is started the
  moment the last returns), and those are lifted (ssa_engine.h ssa_fresh).
- With "Run the unit ahead" on, a lift asked for was spent on the unit's last writes for the text before, in the
  silence between the two (bl_host.c's lift_next; src/csrc/blazie/test_line_lift.c's ahead_pause): only the voice's
  first text was lifted.

Android's own TextToSpeech client, bound to this engine by package name (the system's default engine is left alone),
renders to files, never aloud (TtsSelfTest's lift), in three starts of the app, so each "camera" follows the same
"clock" on a unit just started: queued behind it (a); sent 250 ms after it was done, as when the listener moves on
(b); and queued again (c).  Once with run ahead off, once with it on:
  service   the service took (a)'s and (c)'s "camera" for queued and (b)'s for fresh; the longest a queued request
            came after the last returned, against the service's limit
  queued    a "camera" queued behind "clock" is the same both times, sample for sample: what not lifted is
  moved     the "camera" moved to is not that: lifted

    python test_device_lift.py            (a debug build installed, the English Braille Lite's firmware imported;
                                          ANDROID_SERIAL picks the device)
    python test_device_lift.py --control  the screen's test hook --ez liftbreak true (no request is ever fresh, as it
                                          was): must FAIL service and moved, both times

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
KT = os.path.join(D.T.REPO, "src", "platforms", "android", "app", "src", "main", "kotlin", "com", "ssi263speech", "tts",
                  "RequestOrder.kt")


def saved_lift():
    """The setting the device holds now: 1, 0, or -1 when never set."""
    r = D.adb("shell", "run-as", PKG, "cat", D.PREFS)
    m = re.search(rb'<boolean name="line_lift" value="(true|false)"', r.stdout or b"")
    return -1 if not m else int(m.group(1) == b"true")


def set_lift(v):
    D.adb("shell", "am", "force-stop", PKG, check=True)
    D.adb("shell", "am", "start", "-W", "-n", ACT, "--ei", "setlinelift", str(v), check=True)
    time.sleep(1.0)


def three_starts(control):
    """(a), (b) and (c): each "camera"'s samples, how the service took it and how long after the last request it
    came; None when a start did not finish (the log's tail is printed)"""
    pcm, kinds, gaps, logs = {}, {}, {}, ""
    for name, gap in (("a", -1), ("b", GAP_MS), ("c", -1)):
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
        logs += log
        # the service's line for "camera", the second of the start's two requests
        said = re.findall(r"SsiTts.*?: \d+ samples at \d+ Hz, stopped=(?:true|false).*?, (fresh|queued) "
                          r"\((-?\d+) ms after the last returned\)", log)
        r = D.adb("exec-out", "run-as", PKG, "cat", "files/lift.wav")
        pcm[name] = r.stdout[44:] if r.returncode == 0 and len(r.stdout) > 44 else None
        if len(said) == 2:
            kinds[name], gaps[name] = said[1][0], int(said[1][1])
    if len(kinds) != 3 or None in pcm.values():
        print(logs[-2500:])
        print("FAIL service  the starts did not finish: \"camera\" logged in %d of 3, files %s (is the debug build "
              "installed, and the English Braille Lite's firmware imported?)" % (
                  len(kinds), ", ".join(n for n in "abc" if pcm[n]) or "none"))
        return None
    return pcm, kinds, gaps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--control", action="store_true")
    a = ap.parse_args()
    limit = int(re.search(r"const val QUEUED_WITHIN_MS = (\d+)L", open(KT, encoding="utf-8").read()).group(1))
    voice, lift, ahead = D.saved_voice(), saved_lift(), D.saved_run_ahead()
    bad = 0
    try:
        D.set_voice(D.VOICE["braillelite"])
        set_lift(1)
        for run_ahead in (0, 1):
            D.set_run_ahead(run_ahead)
            how = "run ahead %s" % ("on" if run_ahead else "off")
            got = three_starts(a.control)
            if got is None:
                bad += 1
                break
            pcm, kinds, gaps = got
            ok = kinds["a"] == kinds["c"] == "queued" and kinds["b"] == "fresh"
            print("%-4s service  %s: \"camera\" taken as %s, %s, %s; a queued one came at most %d ms after the last "
                  "returned (the limit %d ms), the one moved to %d ms" % (
                      "ok" if ok else "FAIL", how, kinds["a"], kinds["b"], kinds["c"], max(gaps["a"], gaps["c"]),
                      limit, gaps["b"]))
            bad += not ok
            ok = pcm["a"] == pcm["c"]
            print("%-4s queued   %s: \"camera\" queued behind \"clock\", twice: %s (%d and %d samples)" % (
                "ok" if ok else "FAIL", how, "the same" if ok else "NOT the same", len(pcm["a"]) // 2,
                len(pcm["c"]) // 2))
            bad += not ok
            ok = pcm["b"] != pcm["a"]
            print("%-4s moved    %s: \"camera\" %d ms after \"clock\" was done: %s" % (
                "ok" if ok else "FAIL", how, GAP_MS,
                "not as the queued one: lifted" if ok else "AS the queued one: not lifted"))
            bad += not ok
    finally:
        D.set_run_ahead(ahead)
        set_lift(lift)
        D.set_voice(voice)
        D.adb("shell", "am", "force-stop", PKG)
    print("lift on the phone: %s" % ("%d FAILED" % bad if bad else "all ok"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
