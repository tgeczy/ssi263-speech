"""NVDA's rule for a setting's property, for the stand-in NVDAs of these tests.

NVDA never calls a driver's _get_rate or _set_rate by name: it reads and writes `synth.rate`, a property its
metaclass (baseObject.AutoPropertyType) makes when a class is created -- from the accessors in THAT class's own body,
not the ones it inherits:

    both in the body        a property with that getter and that setter
    only _set_x             a property with that setter; the getter is looked for in the bases
    only _get_x             read-only by omission: an inherited _set_x is NOT used.  Writing does not fail either --
                            the value lands in a plain attribute of the instance, which then hides the getter
    neither                 whatever a base class made is inherited
    a class that is not     nothing at all: its accessors are ordinary methods no property calls (a plain mixin)
    NVDA's

A stand-in whose SynthDriver has no such metaclass, or one that looks both accessors up through the bases, cannot see
a setting that NVDA would leave dead.  This one follows the rule.  The rule was read in NVDA 2026.2's baseObject.py
(AutoPropertyType.__init__) and the table above says what was found there; the code below is our own, written from
the table -- NVDA is GPL, and none of its source is copied here.  unit_settings.py holds the units' drivers to the
rule, and its "rule" case holds this file to the table.
"""


class Getter:
    """What a lone _get_x becomes.  Not a data descriptor, as NVDA's is not: an assignment goes to the instance."""

    def __init__(self, fget):
        self.fget = fget

    def __get__(self, obj, cls=None):
        return self if obj is None else self.fget(obj)


class AutoPropertyType(type):
    def __init__(cls, name, bases, ns):
        super().__init__(name, bases, ns)
        for prop in sorted({k[5:] for k in ns if k[:5] in ("_get_", "_set_")}):
            getter, setter = ns.get("_get_" + prop), ns.get("_set_" + prop)
            if getter is None:
                for base in bases:
                    getter = getattr(base, "_get_" + prop, None)
                    if getter:
                        break
            setattr(cls, prop, property(getter, setter) if setter else Getter(getter))
