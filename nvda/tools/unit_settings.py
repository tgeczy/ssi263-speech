"""Every setting of every unit's driver, written as NVDA writes it and read back from the driver itself.

The units' drivers are made from shared base classes (nvda/shared/ssi263_unit.py), and NVDA makes a setting's
property only from the accessors in a class's own body (nvda_properties.py has the rule).  Two mistakes follow from
that, and neither raises anything -- the control is in NVDA's dialog, moves, and does nothing:

    a driver that overrides only _get_x of a pair it inherits (NVDA drops the inherited setter)
    accessors moved into a class that is not an NVDA driver class (no property is ever made of them)

Reading the attribute back does not show either: the value NVDA wrote sits in a plain attribute of the instance and
reads back as written.  So for every unit here, and every setting it declares:

    made      the class has a real property for it, with a getter and a setter, and they are the functions the
              driver's own _get_x and _set_x are.  The class alone: every unit staged, its firmware here or not
    kept      a value other than the current one, written as NVDA writes it (setattr), is what the driver's own
              _get_x() returns, and no attribute of the instance hides the property.  A setting whose list holds one
              value (a unit with one voice) has only "made", and is named; one with no list at all fails
    rule      the stand-in's rule itself, case by case, as nvda_properties.py's table has it

    python unit_settings.py [<_ssi263_unified folder>]        exit 1 on any failure
    UNIT_SETTINGS_BREAK=getter   every driver given a subclass that overrides only _get_rate -- must fail: rate
    UNIT_SETTINGS_BREAK=mixin    the volume's property taken off the class that made it, its accessors left as the
                                 ordinary methods they are in a class that is not NVDA's -- must fail: volume

"kept" starts the unit, so a unit whose firmware is not here has only "made", and the last line says for how many
each was done: that is not a pass of "kept" for it.  (The Super Voice's program is the user's own, in NVDA's
configuration folder.)  Build first: nvda/build_ssi263.py.
"""
import importlib
import inspect
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from nvda_properties import AutoPropertyType, Getter      # noqa: E402

UNITS = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "dist", "ssi263-build",
                                                           "synthDrivers", "_ssi263_unified")
BREAK = os.environ.get("UNIT_SETTINGS_BREAK", "")
MODULES = ("blazie", "speakout", "accentmini", "mockingboard", "smartalk", "synphonix", "supervoice")
failures = 0


def check(name, ok, detail):
    global failures
    print("%-4s %-5s %s" % ("ok" if ok else "FAIL", name, detail))
    failures += not ok


# ---- the stand-in NVDA: enough for a driver to start, its SynthDriver with NVDA's property rule -----------------
def module(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


class Player:
    def __init__(self, *a, **k):
        pass

    def feed(self, data, onDone=None):
        if onDone:
            onDone()

    def stop(self):
        pass

    idle = close = stop

    def pause(self, switch):
        pass


class Setting:
    def __init__(self, id, *a, **k):
        self.id = id


class Quiet:
    """NVDA's log: a unit's own messages are not this test's business"""
    def __getattr__(self, name):
        return lambda *a, **k: False


class Base(metaclass=AutoPropertyType):
    VoiceSetting = staticmethod(lambda: Setting("voice"))
    RateSetting = staticmethod(lambda: Setting("rate"))
    PitchSetting = staticmethod(lambda: Setting("pitch"))
    VolumeSetting = staticmethod(lambda: Setting("volume"))
    VariantSetting = staticmethod(lambda: Setting("variant"))
    InflectionSetting = staticmethod(lambda: Setting("inflection"))

    def __init__(self):
        pass


class Signal:
    def notify(self, **kw):
        pass


class Command:
    def __init__(self, *a, **k):
        pass


module("nvwave", WavePlayer=Player)
module("config", conf={"audio": {"outputDevice": "default"}, "speech": {"outputDevice": "default"}})
module("synthDriverHandler", SynthDriver=Base, VoiceInfo=lambda *a: a, synthIndexReached=Signal(),
       synthDoneSpeaking=Signal())
module("autoSettingsUtils")
module("autoSettingsUtils.utils", StringParameterInfo=lambda *a: a)
module("autoSettingsUtils.driverSetting", BooleanDriverSetting=Setting, DriverSetting=Setting)
module("logHandler", log=Quiet())
_commands = module("speech.commands", IndexCommand=Command, PitchCommand=Command, LangChangeCommand=Command,
                   BreakCommand=Command)
module("speech", commands=_commands)
_package = types.ModuleType("synthDrivers")          # NVDA's package, with the add-on's units on it
_package.__path__ = [UNITS]
sys.modules["synthDrivers"] = _package


# ---- rule: the stand-in against its own table ---------------------------------------------------------------
def rule():
    class Both(Base):
        def __init__(self):
            self.v = 1

        def _get_x(self):
            return self.v

        def _set_x(self, v):
            self.v = v

    class GetterOnly(Both):
        def _get_x(self):
            return self.v

    class SetterOnly(Both):
        def _set_x(self, v):
            self.v = v * 10

    class Neither(Both):
        pass

    class Plain:
        def _get_y(self):
            return self.v

        def _set_y(self, v):
            self.v = v

    class Mixed(Plain, Both):
        pass

    got = []
    for cls, attr in ((Both, "x"), (GetterOnly, "x"), (SetterOnly, "x"), (Neither, "x"), (Mixed, "y")):
        o = cls()
        setattr(o, attr, 5)
        got.append(getattr(o, "_get_" + attr)())
    # a pair: written; a lone getter: the write lost; a lone setter: its own, the base's getter; inherited: written;
    # a plain mixin's pair: lost
    check("rule", got == [5, 1, 50, 5, 1], "both, getter only, setter only, neither, a plain mixin: the driver's own "
          "getter after a write of 5 says %s (5, 1, 50, 5, 1 wanted)" % got)


# ---- the units ---------------------------------------------------------------------------------------------
class NoList(Exception):
    """a setting that is neither a number nor a switch and has no list of values to choose from"""


def other_value(d, sid, now):
    """a value this setting can take that is not `now`; None when its list holds no other"""
    if isinstance(now, bool):
        return not now
    if isinstance(now, int):
        return 37 if now != 37 else 61
    name = "available%ss" % sid.capitalize()             # (NVDA's own name for the list)
    available = getattr(d, name, None)
    if not available:
        raise NoList(name)
    for value in available:
        if value != now:
            return value
    return None


def owner(cls, attr):
    """the class in cls's line that has attr in its own body"""
    return [c for c in cls.__mro__ if attr in vars(c)][0]


def unit(name):
    """(made checked, kept checked) for one unit's driver"""
    mod = importlib.import_module("synthDrivers." + name)
    cls = mod.SynthDriver
    if BREAK == "getter":
        # the first mistake itself: a driver made from this one that changes how the rate is read, and writes no setter
        cls = type(cls)("SynthDriver", (cls,), {"_get_rate": lambda self: self._rate})
    elif BREAK == "mixin":
        # the second, as it leaves a class: the volume's accessors there, ordinary methods, and no property of them
        # (the units' drivers are made from ONE UnitDriver since 0.9.8, the add-on holding ssi263_unit.py once: where
        # an earlier unit's turn here has taken the property off that class, it is off for this unit too)
        for c in cls.__mro__:
            if "volume" in vars(c):
                delattr(c, "volume")
                break
    ids = [s.id for s in cls.supportedSettings]
    for sid in ids:                              # (needs no firmware: the class alone)
        made = inspect.getattr_static(cls, sid, None)
        getter, setter = getattr(cls, "_get_" + sid, None), getattr(cls, "_set_" + sid, None)
        what = ("a read-only getter (a lone _get_%s in %s: the inherited setter is dropped)"
                % (sid, owner(cls, "_get_" + sid).__name__)
                if isinstance(made, Getter) else "no property at all" if not isinstance(made, property)
                else "a property")
        ok = (isinstance(made, property) and made.fget is not None and made.fset is not None
              and made.fget is getter and made.fset is setter)
        check("made", ok, "%s %s: %s%s" % (name, sid, what, "" if ok or not isinstance(made, property) else
                                            ", but not of the driver's own _get_/_set_"))
    if not cls.check():
        print("skip  kept  %s: its firmware (or the library) is not here -- no value written, NOT tested" % name)
        return False
    d = cls()
    try:
        for sid in ids:
            now = getattr(d, "_get_" + sid)()
            try:
                new = other_value(d, sid, now)
            except NoList as e:
                check("kept", False, "%s %s: %r, and no %s to take another value from" % (name, sid, now, e))
                continue
            if new is None:
                print("      kept  %s %s: one value only (%r), nothing to write" % (name, sid, now))
                continue
            setattr(d, sid, new)                 # as NVDA's loadSettings and its dialog write it
            after = getattr(d, "_get_" + sid)()
            check("kept", after == new and sid not in vars(d),
                  "%s %s: %r written over %r, the driver says %r%s"
                  % (name, sid, new, now, after, ", and the value sits in the instance, hiding the property"
                     if sid in vars(d) else ""))
    finally:
        d.terminate()
        d._worker.join(60)                       # (still booting its unit, perhaps: it ends once that is done)
    return True


def main():
    if not os.path.isdir(UNITS):
        print("FAIL no built add-on at %s (nvda/build_ssi263.py)" % UNITS)
        return 1
    rule()
    here = [m for m in MODULES if os.path.isfile(os.path.join(UNITS, m + ".py"))]
    kept = [m for m in here if unit(m)]
    check("units", bool(kept), "made: %d of the %d units' drivers (%s); kept: %d of them (%s)"
          % (len(here), len(MODULES), ", ".join(here) or "none", len(kept), ", ".join(kept) or "none"))
    print("%d failure(s)" % failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
