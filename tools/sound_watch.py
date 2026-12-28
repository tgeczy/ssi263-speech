"""What a test run plays through the sound card, measured without ears: Windows' own level meter for each program's
sound, read while the checks run.

A hidden desktop (hidden_desktop.py) keeps a check's windows out of sight, but sound has no desktop: a program that
opens the sound card is heard wherever it runs.  Windows keeps an audio session for every program playing on an
output device, with a peak meter (IAudioMeterInformation) that is 0.0 while the program plays nothing or digital
silence.  watch() reads those meters several times a second and keeps, for each program, the loudest it was.  So
"this check made no sound" is a number from Windows, not somebody's memory of a quiet afternoon.

    from sound_watch import Watch
    w = Watch(who=lambda: {pid: "its check", ...})  # the programs to listen to, asked afresh at each reading
    w.start(); ...; heard = w.stop()    # {(pid, whose): (program, loudest peak 0..1)}, each that opened the card
    w.system                            # the loudest the system sounds (a message box's ding) were meanwhile

The meter holds one device period (about 10 ms) at a time, so a click shorter than the time between two readings can
be missed; speech, a tone or a ding cannot.  The system sounds belong to no program, so a ding is known to have
happened but not who asked for it.  Windows only: elsewhere Watch does nothing and hears nothing.

    python sound_watch.py [seconds]     # every program heard on this machine in that time, and the system sounds
"""
import ctypes
import ctypes.wintypes as wt
import os
import sys
import threading
import time

WINDOWS = os.name == "nt"
EVERY_S = 0.04
S_OK = 0


def card():
    """this machine has a sound card to play through"""
    return WINDOWS and ctypes.WinDLL("winmm").waveOutGetNumDevs() > 0


class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]


def _guid(text):
    g = GUID()
    ctypes.oledll.ole32.CLSIDFromString(text, ctypes.byref(g))
    return g


def _call(obj, index, *args):
    """the COM method at `index` of obj's table, every argument as given (pointers and integers): its HRESULT"""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    types = [ctypes.c_void_p] + [type(a) if isinstance(a, (ctypes.c_int, ctypes.c_uint, ctypes.c_ulong))
                                 else ctypes.c_void_p for a in args]
    return ctypes.WINFUNCTYPE(ctypes.c_long, *types)(table[index])(obj, *args)


def _release(obj):
    if obj:
        _call(obj, 2)


def _ask(obj, iid):
    """obj's other interface, or None"""
    out = ctypes.c_void_p()
    return out if _call(obj, 0, ctypes.byref(iid), ctypes.byref(out)) == S_OK and out else None


class _Sessions:
    """the audio sessions of every active output device, read on the thread that made this"""

    def __init__(self):
        self.clsid = _guid("{BCDE0395-E52F-467C-8E3D-C4579291692E}")        # MMDeviceEnumerator
        self.i_enum = _guid("{A95664D2-9614-4F35-A746-DE8DB63617E6}")       # IMMDeviceEnumerator
        self.i_manager = _guid("{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}")    # IAudioSessionManager2
        self.i_control2 = _guid("{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}")   # IAudioSessionControl2
        self.i_meter = _guid("{C02216F6-8C67-4B5B-9D00-D008E73E0064}")      # IAudioMeterInformation
        ctypes.oledll.ole32.CoInitializeEx(None, 0)                         # COINIT_MULTITHREADED
        self.devices = ctypes.c_void_p()
        ctypes.oledll.ole32.CoCreateInstance(ctypes.byref(self.clsid), None, 23, ctypes.byref(self.i_enum),
                                             ctypes.byref(self.devices))    # CLSCTX_ALL

    def read(self):
        """[(pid, is the system sounds, peak)] for every session there is now"""
        out, found, n = [], ctypes.c_void_p(), wt.UINT()
        # EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE)
        if _call(self.devices, 3, ctypes.c_int(0), wt.DWORD(1), ctypes.byref(found)) != S_OK:
            return out
        _call(found, 3, ctypes.byref(n))
        for i in range(n.value):
            device, manager, sessions, count = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_int()
            if _call(found, 4, wt.UINT(i), ctypes.byref(device)) != S_OK:
                continue
            if _call(device, 3, ctypes.byref(self.i_manager), wt.DWORD(23), ctypes.c_void_p(),
                     ctypes.byref(manager)) == S_OK:                        # IMMDevice::Activate
                if _call(manager, 5, ctypes.byref(sessions)) == S_OK:       # GetSessionEnumerator
                    _call(sessions, 3, ctypes.byref(count))
                    for k in range(count.value):
                        one = ctypes.c_void_p()
                        if _call(sessions, 4, ctypes.c_int(k), ctypes.byref(one)) == S_OK:
                            out.append(self._one(one))
                            _release(one)
                    _release(sessions)
                _release(manager)
            _release(device)
        _release(found)
        return [s for s in out if s]

    def _one(self, session):
        control, meter = _ask(session, self.i_control2), _ask(session, self.i_meter)
        try:
            if not control or not meter:
                return None
            pid, peak = wt.DWORD(), ctypes.c_float()
            _call(control, 14, ctypes.byref(pid))                           # GetProcessId
            system = _call(control, 15) == S_OK                             # IsSystemSoundsSession (S_FALSE: no)
            _call(meter, 3, ctypes.byref(peak))                             # GetPeakValue
            return int(pid.value), system, float(peak.value)
        finally:
            _release(control)
            _release(meter)

    def close(self):
        _release(self.devices)
        ctypes.oledll.ole32.CoUninitialize()


class Watch:
    """The loudest each watched program was between start() and stop().

    who: a function giving, at each reading, the programs to listen to as {process id: whose it is} (None: every
    program on the machine, each nobody's); name: a function from a process id to what to call the program;
    ding: called with the level when the system sounds start to be heard (once for each sound)."""

    def __init__(self, who=None, name=None, ding=None):
        self.who, self.name, self.ding = who, name or (lambda pid: "pid %d" % pid), ding
        self.system, self.readings, self.error = 0.0, 0, ""
        self._heard, self._lock = {}, threading.Lock()      # (process id, whose) -> (its name, its loudest peak)
        self._stop, self._thread = threading.Event(), None

    def start(self):
        if WINDOWS:
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
        return self

    def heard(self):
        """{(process id, whose): (program, loudest peak)} so far, for every watched program that opened the card"""
        with self._lock:
            return dict(self._heard)

    def after_a_reading(self, timeout=1.0):
        """returns once one whole reading has been taken from now (what a program played last is then counted)"""
        n, t0 = self.readings, time.monotonic()
        while self._thread and self._thread.is_alive() and self.readings < n + 2 and time.monotonic() - t0 < timeout:
            time.sleep(0.005)

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(5)
        return self.heard()

    def _run(self):
        try:
            sessions = _Sessions()
        except Exception as e:
            self.error = "the sound devices could not be asked: %s: %s" % (type(e).__name__, e)
            return
        ringing = False
        try:
            while not self._stop.is_set():
                mine = None if self.who is None else dict(self.who())
                system = 0.0
                for pid, is_system, peak in sessions.read():
                    if is_system:
                        system = max(system, peak)
                    elif mine is None or pid in mine:
                        key = (pid, None if mine is None else mine[pid])
                        with self._lock:
                            was = self._heard.get(key)
                            self._heard[key] = (was[0] if was else self.name(pid), max(peak, was[1] if was else 0.0))
                self.system = max(self.system, system)
                if system > 0 and not ringing and self.ding:
                    self.ding(system)
                ringing = system > 0
                self.readings += 1
                self._stop.wait(EVERY_S)
        except Exception as e:              # whatever ends the listening is said: a run not listened to is no pass
            self.error = "the sound devices could not be read: %s: %s" % (type(e).__name__, e)
        finally:
            sessions.close()


def main():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from hidden_desktop import image_name
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 5.0
    w = Watch(name=lambda pid: image_name(pid) or "pid %d" % pid).start()
    time.sleep(seconds)
    for (pid, _whose), (name, peak) in sorted(w.stop().items()):
        print("%-28s pid %-6d loudest %.5f%s" % (name, pid, peak, "" if peak else "  (the card open, nothing played)"))
    print("system sounds: loudest %.5f; %d readings in %.1f s%s" % (w.system, w.readings, seconds,
                                                                   "; " + w.error if w.error else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
