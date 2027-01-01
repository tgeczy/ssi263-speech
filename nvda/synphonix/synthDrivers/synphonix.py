# -*- coding: utf-8 -*-
"""NVDA synthesizer driver: Artic's SynPhonix 215 talking through an emulated SSI-263.

The SynPhonix 215 was an ISA card with an Artic-263 (an SSI-263) and little else; its text-to-speech ran on the PC, in
Artic's own DOS program VEST.COM (version 1.60, the "Special Release For Artic Visions" that Business Vision 3.08
loads first).  Here that program runs on MAME's 8086 inside NVDA's process, in ssi263speech.dll (src/csrc/synphonix:
the card and the host's lockstep with the chip, sp_host.h; the voice's text path, sp_voice.h): its letter-to-sound
rules, its lexicon and its inflection are the originals, driving a register-level model of the SSI-263.  Nothing is
recorded or concatenated.

NVDA's side (the worker thread, the player, index and done callbacks, cancel) is the units' shared one,
ssi263_unit.py's TextBoxDriver; this file declares what is the SynPhonix's.

The settings are VEST's own offsets (sp_voice.h): rate and pitch on NVDA's scales, its inflection on or off; the volume
is the audio's.  VEST has no tone and no index marks of its own: each index is reported at its share of the line, as
on the Mockingboard.  It runs inside the 0.8 add-on's driver (synthDrivers/ssi263.py), not as an add-on of its own.
The software is Artic Technologies', not ours.
"""

import os

from autoSettingsUtils.driverSetting import BooleanDriverSetting, DriverSetting

_HERE = os.path.dirname(__file__)
_ENGINE_DIR = os.path.join(_HERE, "_ssi263_synphonix")
_SHARED_DIR = os.path.join(_HERE, "_ssi263_shared")

# the engine is this add-on's own package, imported relatively and never through sys.path (speakout.py)
from ._ssi263_shared import ssi263_rates as rates
from ._ssi263_shared.ssi263speech import SynPhonixC, dll_path
from ._ssi263_shared.ssi263_unit import TextBoxDriver
from ._ssi263_shared.ssi263_unit import _first      # noqa: F401 (the tests reach the feed module here)

PART = 240                                # the characters the voice takes as one part (sp_voice.h's SPV_PART)

FIRMWARE = os.path.join(_ENGINE_DIR, "VEST.COM")
DLL = dll_path(_SHARED_DIR)
VOICES = (("vest", "Artic SynPhonix", FIRMWARE),)


class SynthDriver(TextBoxDriver):
    name = "synphonix"
    description = "Artic SynPhonix (SSI-263 emulation)"

    supportedSettings = (
        TextBoxDriver.VoiceSetting(),
        TextBoxDriver.RateSetting(),
        TextBoxDriver.PitchSetting(),
        TextBoxDriver.VolumeSetting(),
        BooleanDriverSetting("voiceInflection", "Voice &inflection (the unit's own on/off)", defaultVal=True),
        BooleanDriverSetting("joinPhrases", "&Join phrases (fewer pauses between words)", defaultVal=True),
        BooleanDriverSetting("numberWords", "Custom n&umber processing (fix digit-by-digit numbers)", defaultVal=True),
        DriverSetting(rates.SETTING_ID, rates.SETTING_LABEL, defaultVal=str(rates.DEFAULT)),
    )

    UNIT = "SynPhonix"
    THREAD = "synphonix-ssi263"
    SPEECH_FAILED = "speech failed; booting the emulated card again"
    BOX = SynPhonixC
    DLL = DLL
    VOICES = VOICES
    PART = PART
    FAULT = "the emulated SynPhonix failed"

    def _settings(self, startVoice):
        super()._settings(startVoice)
        # rate 50: VEST's own rate offset, 2 (sp_voice.c DEF_RATE); pitch 50: its own pitch (offset 0)
        self._inflection = True

    def _apply(self, box):
        box.set(self._rate, self._pitch, self._volume, self._inflection, self._numbers)

    def _get_voiceInflection(self):
        return self._inflection

    def _set_voiceInflection(self, v):
        self._inflection = bool(v)
