# -*- coding: utf-8 -*-
"""NVDA synthesizer driver: Speech Systems' Super Voice (1984) talking through an emulated SSI-263.

The Super Voice was a cartridge for the Tandy Color Computer with an SSI-263 on it; its text-to-speech, SUPERTOK.BIN
(Del Software for Speech Systems), ran on the computer's 6809.  Here that program runs unchanged on MAME's 6809 inside
NVDA's process, in ssi263speech.dll (src/csrc/supervoice: the host, sv_host.h; the voice's text path, sv_voice.h): its
letter-to-sound rules, its dictionary and its inflection are the originals, driving a register-level model of the
SSI-263.  Nothing is recorded or concatenated.

NVDA's side (the worker thread, the player, index and done callbacks, cancel) is the units' shared one,
ssi263_unit.py's TextBoxDriver; this file declares what is the Super Voice's.

No package carries the program (Tomi, 2026-11-23: the Color Computer Archive keeps the disk): the user downloads it, or
imports their own copy, through "SSI-263 speech data" in NVDA's Tools menu (globalPlugins/ssi263Speech/data.py), into
NVDA's configuration folder (ssi263_userfw.py), which this driver reads every time it looks -- the voice appears the
moment the file is there.

The settings are the program's own control codes (sv_voice.h): rate and pitch on NVDA's scales; the volume is the
audio's.  The program reads money and numbers itself, up to the trillions, so the custom number processing is off by
default.  It has no tone, no inflection switch and no index marks of its own: each index is reported at its share of
the line, as on the Mockingboard.  It runs inside the 0.8 add-on's driver (synthDrivers/ssi263.py), not as an add-on
of its own.  The software is Speech Systems' and Del Software's, not ours.
"""

import os

from autoSettingsUtils.driverSetting import BooleanDriverSetting, DriverSetting

_HERE = os.path.dirname(__file__)
_SHARED_DIR = os.path.join(_HERE, "_ssi263_shared")     # (no folder of its own: the add-on never carries its program)

# the engine is this add-on's own package, imported relatively and never through sys.path (speakout.py)
from ._ssi263_shared import ssi263_rates as rates
from ._ssi263_shared import ssi263_userfw as userfw
from ._ssi263_shared.ssi263speech import SuperVoiceC, dll_path
from ._ssi263_shared.ssi263_unit import TextBoxDriver
from ._ssi263_shared.ssi263_unit import _first      # noqa: F401 (the tests reach the feed module here)

PART = 200                                # the characters the voice takes as one part (sv_voice.h's SVV_PART)

DLL = dll_path(_SHARED_DIR)
VOICES = (("supertok", "Speech Systems Super Voice", userfw.supervoice_path),)   # the file's place: asked each time


class SynthDriver(TextBoxDriver):
    name = "supervoice"
    description = "Speech Systems Super Voice (SSI-263 emulation)"

    supportedSettings = (
        TextBoxDriver.VoiceSetting(),
        TextBoxDriver.RateSetting(),
        TextBoxDriver.PitchSetting(),
        TextBoxDriver.VolumeSetting(),
        BooleanDriverSetting("joinPhrases", "&Join phrases (fewer pauses between words)", defaultVal=True),
        BooleanDriverSetting("numberWords", "Custom n&umber processing (ordinals; the program reads the rest)",
                             defaultVal=False),
        DriverSetting(rates.SETTING_ID, rates.SETTING_LABEL, defaultVal=str(rates.DEFAULT)),
    )

    UNIT = "Super Voice"
    THREAD = "supervoice-ssi263"
    START_FAILED = "could not start the emulated cartridge"
    SPEECH_FAILED = "speech failed; loading the program again"
    REBOOT_FAILED = "reload failed"
    BOX = SuperVoiceC
    DLL = DLL
    VOICES = VOICES
    PART = PART
    FAULT = "the emulated Super Voice failed"
    NUMBERS = False                      # it reads money and numbers itself (sv_voice.h); voices.c's default too

    def _apply(self, box):
        # rate 50: the program's own rate, ^S11 (sv_voice.c RATE_DEFAULT); pitch 50: its own inflection level,
        # ^IT14 (PITCH_DEFAULT)
        box.set(self._rate, self._pitch, self._volume, self._numbers)
