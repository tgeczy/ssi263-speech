# -*- coding: utf-8 -*-
"""NVDA's side of a unit's driver: what the units' drivers had word for word, in one place.

Every unit's driver (blazie.py, speakout.py, accentmini.py, mockingboard.py, smartalk.py, synphonix.py, supervoice.py)
keeps NVDA's side of its unit: a player, a queue and a worker thread, the settings NVDA shows, index and done
notifications, cancel.  Each was written from the one before it, and sixteen of their methods were the same in all
seven; a fix to any of them was seven fixes.  They are here once:

  UnitDriver      what all seven share: the player, pause and terminate, the settings every unit has (rate, pitch,
                  volume, join phrases, sample rate), an index handed on, the indexes a fault left owed; and speak
                  and cancel as five have them (the Braille Lite's are its own, the Accent's speak too).
  BoxDriver       the worker of a unit that is one object of ssi263speech.dll (its "box"): boot, a job at a time, a
                  new sample rate or voice before a job, a reboot after a fault.  The Speak-Out and the four below.
  TextBoxDriver   a box that takes a text and speaks it (say, then render until done): the Mockingboard, the SmarTalk,
                  the SynPhonix, the Super Voice.  A driver of these declares its box, its voices and its settings.

These are NVDA driver classes, not mixins, and have to be.  NVDA makes a setting's property from _get_x / _set_x
when a class is created, from that class's own body alone (baseObject.AutoPropertyType): in a plain mixin the
accessors would become nothing, the control there and without effect.  For the same reason a driver that changes one
of a pair writes BOTH in its own body: with only _get_x there, NVDA makes a read-only property and the inherited
_set_x is never called, with no error.  nvda/tools/unit_settings.py holds every setting of every unit to that.
(And NVDA takes every method named _get_x, _set_x or _del_x for a property's: a helper gets another name.)

The tests' controls are class attributes (FLOW, CANCEL_FIRST, OWN_MARKS): a test sets them on the unit's SynthDriver.

The builders put this file once into the add-on, in synthDrivers/_ssi263_unified/_ssi263_shared with the other shared
ones and the library (README.md; up to 0.9.6 each unit's folder held its own copy), so it imports them relatively,
and NVDA, which lists no module below a name starting with "_", never takes it for a synthesizer.
"""

import os
import queue
import threading

import nvwave
from synthDriverHandler import SynthDriver, VoiceInfo, synthIndexReached, synthDoneSpeaking
from autoSettingsUtils.utils import StringParameterInfo
from logHandler import log
import speech.commands

from . import ssi263_rates as rates
try:
    from . import ssi263_flow as _flow       # say all's lines as one line to the unit
except ImportError:                          # an engine from before it: each text a line of its own
    _flow = None
try:
    from . import ssi263_feed as _first      # an utterance's first feed is never a sliver
except ImportError:                          # an engine from before it
    _first = None

# NVDA's BreakCommand, a pause: honoured where NVDA has it (#71)
BREAK = getattr(speech.commands, "BreakCommand", None)
BREAKS = {BREAK} if BREAK else set()


def nothing():
    """onDone for the end-of-utterance flush: the call is what matters, not the callback."""


def joined(items):
    """NVDA often sends one item in pieces ("select synthesizer", "dialog").  Each piece sent as its own text gets
    the unit's end-of-line pause; joined, they flow."""
    out = []
    for kind, value in items:
        if kind == "text" and out and out[-1][0] == "text":
            out[-1] = ("text", out[-1][1].rstrip() + " " + value.lstrip())
        else:
            out.append((kind, value))
    return out


class UnitDriver(SynthDriver):
    """What every unit's driver does alike.  A subclass supplies __init__, the worker and the unit's own settings."""

    supportedCommands = {speech.commands.IndexCommand, speech.commands.PitchCommand} | BREAKS   # NVDA's pause (#71)
    supportedNotifications = {synthIndexReached, synthDoneSpeaking}
    # The synth NVDA's speech manager knows: this driver, or the 0.8 add-on's driver (synthDrivers/ssi263.py)
    # running it inside -- NVDA drops a notification whose synth is not getSynth().
    notifySynth = None
    FLOW = True              # say all's lines as one line to the unit (the tests' control takes it away)
    CANCEL_FIRST = True      # cancel() empties the queue first (#34; a test's control)
    OWN_MARKS = True         # the unit's own index marks where it has them (... or each index estimated)

    def _whole(self, player):
        """the player behind ssi263_feed.FirstFeed: after a stop or an idle its first feed is never a
        sliver of sound, which NVDA's own silence trim would leave to pop (a listener, 2026-11-20)"""
        return _first.FirstFeed(player, self._out_rate) if _first else player

    def _makePlayer(self):
        import config
        base = dict(channels=1, samplesPerSec=self._out_rate, bitsPerSample=16)
        try:
            from nvwave import AudioPurpose
            purpose = {"purpose": AudioPurpose.SPEECH}
        except Exception:
            purpose = {}

        def modern():
            return nvwave.WavePlayer(outputDevice=config.conf["audio"]["outputDevice"], **base, **purpose)

        def legacy():
            # NVDA 2021-2024: WinMM (or opt-in WASAPI).  WinMM stutters on small blocks
            # unless buffered, which is what NVDA's own eSpeak asked for there.
            return nvwave.WavePlayer(outputDevice=config.conf["speech"]["outputDevice"], buffered=True, **base)

        def default():
            return nvwave.WavePlayer(**base, **purpose)

        last = None
        for attempt in (modern, legacy, default):
            try:
                return attempt()
            except Exception as e:
                last = e
        raise last

    # -- NVDA interface ----------------------------------------------------
    def speak(self, speechSequence):
        items = []
        for item in speechSequence:
            if isinstance(item, str):
                items.append(("text", item))
            elif isinstance(item, speech.commands.IndexCommand):
                items.append(("index", item.index))
            elif isinstance(item, speech.commands.PitchCommand):
                # How NVDA marks a capital: an offset on the user's own 0-100 pitch, for the texts after it until
                # the next PitchCommand.
                items.append(("pitch", item.offset))
            elif BREAK is not None and isinstance(item, BREAK):
                items.append(("break", item.time))          # a pause (#71)
        self._queue.put((self._gen, joined(items) if self._join else items))

    def cancel(self):
        if self.CANCEL_FIRST:
            self._gen += 1               # (#34) before the flag: see the worker's check
        self._cancelFlag.set()
        if self.CANCEL_FIRST:            # (#34) emptied before the player's stop, a call into NVDA's
            while True:                  # C library that lets the worker run and take a job
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    break
        try:
            self._player.stop()
        except Exception:
            pass
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    def pause(self, switch):
        try:
            self._player.pause(switch)
        except Exception:
            pass

    def terminate(self):
        self._stopped = True
        self.cancel()
        self._queue.put(None)
        try:
            self._player.close()
        except Exception:
            pass

    # -- the settings every unit has ----------------------------------------
    def _get_rate(self):
        return self._rate

    def _set_rate(self, v):
        self._rate = max(0, min(100, int(v)))

    def _get_pitch(self):
        return self._pitch

    def _set_pitch(self, v):
        self._pitch = max(0, min(100, int(v)))

    def _get_volume(self):
        return self._volume

    def _set_volume(self, v):
        self._volume = max(0, min(100, int(v)))

    def _get_joinPhrases(self):
        return self._join

    def _set_joinPhrases(self, v):
        self._join = bool(v)

    def _get_availableSamplerates(self):
        return {str(r): StringParameterInfo(str(r), rates.LABELS[r]) for r in rates.RATES}

    def _get_sampleRate(self):
        return str(self._want_rate)

    def _set_sampleRate(self, v):
        # the worker applies it before the next utterance: a new player, the unit booted again at the new rate
        self._want_rate = rates.parse(v) or self._want_rate

    # -- indexes --------------------------------------------------------------
    def _report_owed(self, job):
        """A fault ended the job (#33): what it had fed is let play (idle() calls the indexes already given and
        lets NVDA's ducking go), then the indexes it never handed on are reported, so NVDA, which waits for an
        utterance's last index before it says more, is not left waiting.  Not after a cancel: NVDA wants none."""
        if self._cancelFlag.is_set() or not _first or not getattr(_first, "REPORT_OWED", False):
            return
        try:
            self._player.idle()
        except Exception:
            pass
        if self._cancelFlag.is_set() and getattr(_first, "CANCEL_AFTER_IDLE", True):
            return                       # a cancel came while idle() waited: only this thread clears the flag
        for index in _first.owed(job, getattr(self, "_handed", ())):
            synthIndexReached.notify(synth=self.notifySynth or self, index=index)

    def _notifyIndex(self, index):
        if getattr(self, "_handed", None) is not None:
            self._handed.append(index)
        cb = lambda: synthIndexReached.notify(synth=self.notifySynth or self, index=index)   # noqa: E731
        try:
            self._player.feed(b"", onDone=cb)
        except Exception:
            cb()


class BoxDriver(UnitDriver):
    """The worker of a unit that is one object of ssi263speech.dll.  A subclass supplies _boot (the box for the
    current voice at the current rate), _speakJob, its voice, and the words below."""

    UNIT = None                                          # the unit's name in NVDA's log
    THREAD = None                                        # ... and its worker thread's
    START_FAILED = "could not start the emulated card"
    SPEECH_FAILED = "speech failed; rebooting the emulated card"
    REBOOT_FAILED = "reboot failed"
    VOICE_FAILED = "could not switch to the %s voice"

    def __init__(self, startVoice=None):
        super().__init__()
        self._rate = 50                  # each unit's own default rate and pitch, on NVDA's scale
        self._pitch = 50
        self._volume = 100
        self._join = True
        # Defaults only: NEVER read config.conf["speech"][<driver>] here.  NVDA registers this driver's settings
        # after __init__, and its config caches a failed lookup as missing, so an early read of a new key made
        # NVDA's own loadSettings fail ("setSynth failed ... KeyError: 'voiceInflection'", Tomi, 0.6.0 draft).
        # NVDA applies the saved values through the setters right after; the worker restarts once if needed.
        self._out_rate = self._want_rate = rates.DEFAULT   # the worker switches to _want_rate
        self._settings(startVoice)
        self._player = self._whole(self._makePlayer())
        self._queue = queue.Queue()
        self._cancelFlag = threading.Event()
        self._gen = 0                    # cancels so far: each job carries the count it was queued after
        self._stopped = False
        self._box = None
        # the worker's first boot, for a driver running this one inside (synthDrivers/ssi263.py): set once it
        # is up, with bootError when it failed -- the constructor returning says nothing about the firmware
        self.booted = threading.Event()
        self.bootError = None
        self._worker = threading.Thread(target=self._run, name=self.THREAD, daemon=True)
        self._worker.start()

    def _settings(self, startVoice):
        """the unit's own values as it starts, and its voice (startVoice: synthDrivers/ssi263.py; NVDA gives none)"""

    def _voice_changed(self):
        """the voice wanted is not the one the box was booted for"""
        return False

    def _voice_wanted(self):
        return None

    # -- worker: the only thread that touches the emulated unit ----------------
    def _run(self):
        try:
            self._box = self._boot()
        except Exception as e:
            log.error("%s: %s" % (self.UNIT, self.START_FAILED), exc_info=True)
            self.bootError = e
            self.booted.set()
            return
        self.booted.set()
        while not self._stopped:
            job = self._queue.get()
            if job is None:
                break
            self._cancelFlag.clear()
            gen, job = job
            if self.CANCEL_FIRST and gen != self._gen:
                continue                     # queued before a cancel that came since (#34)
            if self._want_rate != self._out_rate:
                try:
                    self._switch_rate()
                except Exception:
                    log.error("%s: could not switch the sample rate" % self.UNIT, exc_info=True)
            elif self._voice_changed():
                try:
                    self._reboot()
                except Exception:
                    log.error("%s: %s" % (self.UNIT, self.VOICE_FAILED % self._voice_wanted()), exc_info=True)
            self._handed = []                # the job's indexes handed on (_report_owed)
            try:
                self._speakJob(job)
            except Exception:
                log.error("%s %s" % (self.UNIT, self.SPEECH_FAILED), exc_info=True)
                self._report_owed(job)
                try:
                    self._reboot()
                except Exception:
                    log.error("%s %s" % (self.UNIT, self.REBOOT_FAILED), exc_info=True)
            if self._cancelFlag.is_set():
                try:
                    self._box.cancel()           # the unit's flush
                except Exception:
                    pass
                # NVDA stopped the player on its own thread; a block this thread had
                # already computed may have been fed after that and would play at the
                # head of the next utterance.  Stop again from here, after the last feed.
                try:
                    self._player.stop()
                except Exception:
                    pass
            else:
                synthDoneSpeaking.notify(synth=self.notifySynth or self)

    def _reboot(self):
        old, self._box = self._box, self._boot()
        old.close()

    def _switch_rate(self):
        """A new sample rate: the chip renders at the host rate, so a new player and the unit booted again."""
        self._out_rate = self._want_rate
        old, self._player = self._player, self._whole(self._makePlayer())
        try:
            old.close()
        except Exception:
            pass
        self._reboot()


class TextBoxDriver(BoxDriver):
    """A box that takes a text and speaks it.  A subclass declares:

      BOX      its class in ssi263speech.py (made with the library, its voice's firmware file and the sample rate)
      DLL      the library
      VOICES   (voice id, its name, its firmware file -- or a callable giving the file's place, asked each time)
      PART     the characters the voice takes as one part
      FAULT    what the worker's log says when the box reports a fault
    and writes _apply (the box's own settings, before each job) and _settings (their values as it starts)."""

    BOX = None
    DLL = None
    VOICES = ()
    PART = 120
    FAULT = "the emulated unit failed"
    NUMBERS = True                       # "Custom number processing" as the unit starts
    # A text the box refuses is a fault when the box says so.  Not on the Mockingboard, whose driver never asked
    # (the others, written after it, do): kept as it was, for a listening test to decide.
    FAULT_ON_REFUSAL = True

    @classmethod
    def _file(cls, voice):
        fw = dict((v, fw) for v, _name, fw in cls.VOICES)[voice]
        return fw() if callable(fw) else fw

    @classmethod
    def _present(cls):
        if not os.path.isfile(cls.DLL):
            return []
        return [v for v, _name, _fw in cls.VOICES if os.path.isfile(cls._file(v))]

    @classmethod
    def check(cls):
        return bool(cls._present())

    def _settings(self, startVoice):
        self._numbers = self.NUMBERS
        # which voice; the worker boots it
        present = self._present()
        self._model = startVoice if startVoice in present else (present[0] if present else self.VOICES[0][0])
        self._booted = None

    def _get_numberWords(self):
        return self._numbers

    def _set_numberWords(self, v):
        self._numbers = bool(v)

    def _get_availableVoices(self):
        names = dict((v, name) for v, name, _fw in self.VOICES)
        return {v: VoiceInfo(v, names[v], "en") for v in self._present()}

    def _get_voice(self):
        return self._model

    def _set_voice(self, v):
        # the worker boots the other voice before its next job
        if v in self._present():
            self._model = v

    def _voice_changed(self):
        return self._model != self._booted

    def _voice_wanted(self):
        return self._model

    def _boot(self):
        model = self._model
        box = self.BOX(self.DLL, self._file(model), self._out_rate)
        self._booted = model
        return box

    def _apply(self, box):
        """the settings as they are now, to the box"""
        raise NotImplementedError

    def _speakJob(self, items):
        box = self._box
        self._apply(box)
        offset = 0
        for kind, value in (_flow.lines(items) if _flow and self.FLOW and self._join else items):
            if self._cancelFlag.is_set():
                return
            if kind == "break":                  # NVDA's pause: that much silence, here (#71)
                if _flow and hasattr(_flow, "pause"):
                    _flow.pause(value, self._out_rate, self._player.feed, self._cancelFlag.is_set)
                continue
            if kind == "index":
                self._notifyIndex(value)
                continue
            if kind == "line":                   # say all's lines, as one line (ssi263_flow.py); the voice
                # prepares the text itself (in groups of at most PART characters, cut between lines: the voice's
                # own parts)
                for parts, marks, chars in _flow.line_groups(value, lambda t: " ".join(t.split()), self.PART):
                    # the box's own index marks where it has them (the SmarTalk: a Ctrl-F in the text, which its
                    # program counts as speech passes it, st_voice.h), the voice putting them in; else each index
                    # at its share of the line
                    if parts and self.OWN_MARKS and hasattr(box, "say_marked") and box.own_marks():
                        if box.say_marked(" ".join(parts), marks, offset):
                            told = _flow.play_own(box.render, box.reached, self._player.feed, self._notifyIndex,
                                                  self._cancelFlag.is_set)
                            marks[:] = [m for m in marks if m[1] not in told]
                    elif parts and box.say(" ".join(parts), offset):
                        _flow.play_line(box.render, marks, chars, self._player.feed, self._notifyIndex,
                                        self._cancelFlag.is_set)
                    if box.fault:
                        raise RuntimeError(self.FAULT)
                    for _chars, index in marks:  # (nothing was said: the indexes alone)
                        if not self._cancelFlag.is_set():
                            self._notifyIndex(index)
                continue
            if kind == "pitch":
                offset = value or 0
                continue
            if not box.say(value, offset):
                if self.FAULT_ON_REFUSAL and box.fault:
                    raise RuntimeError(self.FAULT)
                continue
            while not self._cancelFlag.is_set():
                pcm, done = box.render()
                if pcm and not self._cancelFlag.is_set():
                    self._player.feed(pcm)
                if done:
                    if box.fault:
                        raise RuntimeError(self.FAULT)
                    break
        if self._cancelFlag.is_set():
            return
        try:
            if self._queue.empty():
                self._player.idle()
            else:
                # NVDA 2021-2023's buffered player holds blocks until it has 300 ms of them,
                # unless a feed carries onDone: without this the last one waited there
                # and came out at the head of the next utterance (a tester, 0.5.0)
                self._player.feed(b"", onDone=nothing)
        except Exception:
            pass
