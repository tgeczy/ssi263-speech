# -*- coding: utf-8 -*-
"""NVDA synthesizer driver: Sweet Micro Systems' Mockingboard talking through an emulated SSI-263 (0.8).

Two voices, the two versions of the card's own text-to-speech, each its own rules: "mockingboard", version 1.1 of 11
March 1985 from the Mockingboard Developers Toolkit (mockingboard-tts-1.1.bin), and "early", the program of
Mockingboard disk 1 (mockingboard-tts-early.bin).  Either runs on
Fake6502 and the board inside NVDA's process, in ssi263speech.dll (src/csrc/mockingboard: the board, the host's
lockstep with the chip, and the voice's text path, mb_voice.h): its letter-to-sound rules and its inflection are the
originals, byte for byte, driving a register-level model of the SSI-263.  Nothing is recorded or concatenated.

NVDA's side (the worker thread, the player, index and done callbacks, cancel) is the units' shared one,
ssi263_unit.py's TextBoxDriver; this file declares what is the Mockingboard's.

It runs inside the 0.8 add-on's driver (synthDrivers/ssi263.py), not as an add-on of its own.  The firmware is
Sweet Micro Systems', not ours.
"""

import os

from autoSettingsUtils.driverSetting import BooleanDriverSetting, DriverSetting

_HERE = os.path.dirname(__file__)
_ENGINE_DIR = os.path.join(_HERE, "_ssi263_mockingboard")
_SHARED_DIR = os.path.join(_HERE, "_ssi263_shared")

# the engine is this add-on's own package, imported relatively and never through sys.path (speakout.py)
from ._ssi263_shared import ssi263_rates as rates
from ._ssi263_shared.ssi263speech import MockingboardC, dll_path
from ._ssi263_shared.ssi263_unit import TextBoxDriver
from ._ssi263_shared.ssi263_unit import _first      # noqa: F401 (the tests reach the feed module here)

PART = 120                                # the characters the voice takes as one part (mb_voice.h's MBV_PART)

FIRMWARE = os.path.join(_ENGINE_DIR, "mockingboard-tts-1.1.bin")
FIRMWARE_EARLY = os.path.join(_ENGINE_DIR, "mockingboard-tts-early.bin")   # Mockingboard disk 1's (0.8)
DLL = dll_path(_SHARED_DIR)
# voice id: (its name, its firmware file) -- the two versions of Sweet Micro's text-to-speech, each its own rules
VOICES = (("mockingboard", "Mockingboard", FIRMWARE), ("early", "Mockingboard, early", FIRMWARE_EARLY))


class SynthDriver(TextBoxDriver):
    name = "mockingboard"
    description = "Mockingboard (SSI-263 emulation)"

    supportedSettings = (
        TextBoxDriver.VoiceSetting(),
        TextBoxDriver.RateSetting(),
        TextBoxDriver.PitchSetting(),
        TextBoxDriver.VolumeSetting(),
        BooleanDriverSetting("joinPhrases", "&Join phrases (fewer pauses between words)", defaultVal=True),
        BooleanDriverSetting("numberWords", "Custom n&umber processing (fix digit-by-digit numbers)", defaultVal=True),
        DriverSetting(rates.SETTING_ID, rates.SETTING_LABEL, defaultVal=str(rates.DEFAULT)),
    )

    UNIT = "Mockingboard"
    THREAD = "mockingboard-ssi263"
    BOX = MockingboardC
    DLL = DLL
    VOICES = VOICES                      # the worker boots the other version before its next job
    PART = PART
    FAULT = "the emulated 6502 did not come back"
    FAULT_ON_REFUSAL = False             # (ssi263_unit.py: as this driver was)

    def _apply(self, box):
        # rate 50: the firmware's rate 8, the toolkit demo's; pitch 50: its inflection 8, the demo's
        box.set(self._rate, self._pitch, self._volume, self._numbers)
