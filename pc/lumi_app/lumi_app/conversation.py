"""The conversation loop: idle -> listening -> thinking -> speaking -> follow-up -> idle.

Faces (only existing display commands):
- listening: ``face E neutral`` + ``face G 0 0`` + ``face LISTEN 1 <ms>`` (the thin bright ring at the rim of the display; it goes out by itself
  when the window would have closed). Shown when Lumi is known to be listening
  (follow-up window, double tap, or speech starting inside a window). Speech in the room
  while idle does not change the face: it is not known to be for Lumi until the name is
  transcribed, and a face that twitches at every voice would look broken.
- thinking: ``face LISTEN 0`` + ``face THINK 1`` (the thinking face: eyes up and scanning, brows swapping, the face swaying, a hand with its finger on
  the chin), always before the brain is called; ``face THINK 0`` as soon as the first sentence is about to be spoken, or when the turn ends.
- speaking: one ``face E <emotion>`` per sentence, just before that sentence's audio.

Half-duplex (v0): mic frames are thrown away from the first audio byte of a reply until
``mute_after_speech_s`` after ``EV SPK END``, because the mic hears the speaker.
"""
from __future__ import annotations

import asyncio
import logging
import math
import time
from dataclasses import dataclass, field
from enum import Enum

from .audio import BYTES_PER_SECOND
from .brain import Brain
from .emotion import Sentence, SentenceSplitter
from .latency import LatencyLog, TurnTimes
from .link import LinkError, LumiLink, PlaybackResult
from .reactions import REACTIONS, Reaction
from .session import Session
from .stt import SpeechToText
from .trigger import Trigger
from .tts import TextToSpeech
from .vad import Utterance, VoiceActivityDetector

log = logging.getLogger(__name__)


class State(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    FOLLOW_UP = "follow_up"


@dataclass
class Settings:
    follow_up_s: float = 8.0
    double_tap_listen_s: float = 8.0
    mute_after_speech_s: float = 0.3
    reactions: bool = True
    barge_in_events: tuple[str, ...] = ("DOUBLE", "LONG")
    playback_timeout_margin_s: float = 3.0
    playback_ahead_s: float = 0.5  # face may lead its sentence by up to this much
    history_turns: int = 6
    profile: str = "default"
    default_language: str = "en"
    robot_name: str = "Lumi"
    frame_bytes: int = 640  # 20 ms mic frames


@dataclass
class Stats:
    """What tests (and a curious owner) can inspect after a run."""

    transcribed: list[Utterance] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)
    dropped_busy: int = 0
    turns: list[TurnTimes] = field(default_factory=list)
    states: list[tuple[float, State]] = field(default_factory=list)
    spoken: list[Sentence] = field(default_factory=list)


class Conversation:
    def __init__(self, link: LumiLink, vad: VoiceActivityDetector, stt: SpeechToText,
                 brain: Brain, tts: TextToSpeech, trigger: Trigger, latency_log: LatencyLog | None,
                 settings: Settings | None = None,
                 reactions: dict[str, Reaction] | None = None) -> None:
        self.link = link
        self.vad = vad
        self.stt = stt
        self.brain = brain
        self.tts = tts
        self.trigger = trigger
        self.latency_log = latency_log
        self.settings = settings or Settings()
        self.reactions = REACTIONS if reactions is None else reactions
        self.session = Session(self.settings.profile, self.settings.default_language, robot_name=self.settings.robot_name)
        self.stats = Stats()
        self.state = State.IDLE
        self._mute_until = 0.0
        self._was_muted = False
        self._busy = False  # a reply or reaction is in progress
        self._utterances: asyncio.Queue[Utterance] = asyncio.Queue(maxsize=4)
        self._turn_task: asyncio.Task | None = None
        self._barging = False
        self._tasks: set[asyncio.Task] = set()

    # ------------------------------------------------------------ top level

    async def run(self) -> None:
        """Run until cancelled. The link must already be connected."""
        await asyncio.gather(self.stt.warm_up(), self.brain.warm_up(), self.tts.warm_up())
        self._set_state(State.IDLE)
        try:
            async with asyncio.TaskGroup() as tg:
                tg.create_task(self._mic_loop(), name="mic")
                tg.create_task(self._event_loop(), name="events")
                tg.create_task(self._utterance_worker(), name="utterances")
                tg.create_task(self._window_watcher(), name="window")
        finally:
            for t in list(self._tasks):
                t.cancel()

    def _spawn(self, coro) -> asyncio.Task:
        t = asyncio.create_task(coro)
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)
        return t

    def _set_state(self, state: State) -> None:
        if state != self.state or not self.stats.states:
            log.info("state %s -> %s", self.state.value, state.value)
        self.state = state
        self.stats.states.append((time.monotonic(), state))

    async def _underruns_since_last(self) -> int:
        """How often the robot's speaker buffer ran dry since the last turn (0 when the robot does not answer)."""
        try:
            now = int((await self.link.speaker_state()).get("underruns", 0))
        except Exception:  # noqa: BLE001 (a diagnostic must never break a turn)
            return 0
        last, self._last_underruns = getattr(self, "_last_underruns", now), now
        return max(0, now - last)

    async def _face(self, cmd: str) -> None:
        try:
            reply = await self.link.face(cmd)
            if not reply.get("ok", False):
                log.warning("face %s refused: %s", cmd, reply)
        except LinkError as e:
            log.warning("face %s failed: %s", cmd, e)

    async def _show_listening(self) -> None:
        await self._end_thinking()
        await self._face("E neutral")
        await self._face("G 0 0")
        window = max(self.settings.follow_up_s, self.settings.double_tap_listen_s)
        await self._face(f"LISTEN 1 {int((window + 1.0) * 1000)}")   # the ring lasts as long as the window, and goes out by itself

    async def _show_thinking(self) -> None:
        await self._face("LISTEN 0")
        await self._face("THINK 1")
        self._thinking_shown = True

    async def _end_thinking(self) -> None:
        if getattr(self, "_thinking_shown", False):
            self._thinking_shown = False
            await self._face("THINK 0")

    # ------------------------------------------------------------ microphone

    def muted(self, t: float) -> bool:
        return t < self._mute_until

    async def _mic_loop(self) -> None:
        was_in_speech = False
        async for frame, t in self.link.mic_frames(self.settings.frame_bytes):
            if self.muted(t):
                if not self._was_muted:
                    self.vad.reset()  # a half-heard utterance across the mute is discarded
                    self._was_muted = True
                    was_in_speech = False
                continue
            self._was_muted = False
            utt = self.vad.process(frame, t)
            if self.vad.in_speech and not was_in_speech:
                self._on_speech_start(t)
            was_in_speech = self.vad.in_speech
            if utt is None:
                continue
            if self._busy:
                self.stats.dropped_busy += 1
                log.debug("utterance dropped: busy")
                continue
            try:
                self._utterances.put_nowait(utt)
            except asyncio.QueueFull:
                self.stats.dropped_busy += 1

    def _on_speech_start(self, t: float) -> None:
        if not self._busy and self.trigger.window_open(t) and self.state == State.FOLLOW_UP:
            self._set_state(State.LISTENING)  # the listening face is already up

    # ------------------------------------------------------------ utterances

    async def _utterance_worker(self) -> None:
        while True:
            utt = await self._utterances.get()
            if self._busy:
                continue
            transcript = await self.stt.transcribe(utt.pcm)
            t_transcript = time.monotonic()
            self.stats.transcribed.append(utt)
            decision = self.trigger.decide(transcript.text, utt.t_speech_end)
            if not decision.addressed:
                if transcript.text.strip():
                    self.stats.ignored.append(transcript.text)
                log.info("not addressed: %r", transcript.text)
                continue
            log.info("heard (%s, %s): %r", decision.reason, transcript.language, transcript.text)
            self._busy = True
            self._turn_task = asyncio.create_task(
                self._run_turn(utt, transcript.text, transcript.language, decision.reason, t_transcript))
            await asyncio.wait([self._turn_task])  # a barge-in cancels it; the worker lives on
            self._turn_task = None

    async def _run_turn(self, utt: Utterance, text: str, language: str, reason: str,
                        t_transcript: float) -> None:
        s = self.settings
        times = TurnTimes(t_speech_end=utt.t_speech_end, t_vad_end=utt.t_detected,
                          t_transcript=t_transcript, trigger=reason, profile=self.session.profile,
                          language=language, utterance_s=utt.seconds)
        self.trigger.close_window()
        session = self.session.with_language(language)
        self._set_state(State.THINKING)
        await self._show_thinking()  # the thinking face, always before the brain is called

        sentences: asyncio.Queue[Sentence | None] = asyncio.Queue()
        audio: asyncio.Queue[tuple[Sentence, bytes] | None] = asyncio.Queue(maxsize=2)
        reply_parts: list[str] = []
        playback = self.link.begin_playback(s.playback_ahead_s)
        result: list[PlaybackResult] = []

        async def think() -> None:
            splitter = SentenceSplitter()
            async for delta in self.brain.reply(text, session):
                if times.t_first_token is None:
                    times.t_first_token = time.monotonic()
                reply_parts.append(delta)
                for sentence in splitter.feed(delta):
                    await sentences.put(sentence)
            for sentence in splitter.flush():
                await sentences.put(sentence)
            await sentences.put(None)

        async def synthesise() -> None:
            # Runs ahead of playback, so sentence n+1 is ready while sentence n plays.
            while (sentence := await sentences.get()) is not None:
                pcm = await self.tts.synthesize(sentence.text, language)
                await audio.put((sentence, pcm))
            await audio.put(None)

        async def speak() -> None:
            while (item := await audio.get()) is not None:
                sentence, pcm = item
                if self.state != State.SPEAKING:
                    self._mute_until = math.inf  # half-duplex: deaf while talking
                    self._set_state(State.SPEAKING)
                await self._end_thinking()
                await self._face(f"E {sentence.emotion}")
                if times.t_first_audio is None:
                    times.t_first_audio = time.monotonic()
                await playback.write(pcm)
                times.sentences += 1
                self.stats.spoken.append(sentence)
            result.append(await playback.finish(s.playback_timeout_margin_s))

        try:
            async with asyncio.TaskGroup() as tg:
                tg.create_task(think())
                tg.create_task(synthesise())
                tg.create_task(speak())
        except asyncio.CancelledError:
            times.outcome = "barge_in" if self._barging else "cancelled"
            times.t_playback_end = time.monotonic()
            times.audio_s = playback.bytes_written / BYTES_PER_SECOND
            self._finish_log(times)
            raise
        except Exception as e:  # a backend failed: say nothing more, show it, recover
            log.exception("turn failed: %s", e)
            times.outcome = "error"
            if playback.bytes_written:
                await self._safe_stop()
            self._end_busy(time.monotonic())
            self._finish_log(times)
            await self._end_thinking()
            await self._face("E sad")
            self._set_state(State.IDLE)
            return

        end = result[0] if result else PlaybackResult(True, time.monotonic(), 0.0)
        times.t_playback_end = end.t_end
        times.spk_end_seen = end.ended
        times.spk_underruns = await self._underruns_since_last()
        times.audio_s = end.seconds
        self.session = session.with_turn(text, "".join(reply_parts), s.history_turns)
        self._end_busy(end.t_end)
        self.trigger.open_window(end.t_end + s.follow_up_s, "followup")
        self._set_state(State.FOLLOW_UP)
        await self._show_listening()
        self._finish_log(times)

    def _end_busy(self, t_end: float) -> None:
        self._mute_until = t_end + self.settings.mute_after_speech_s
        self._busy = False

    def _finish_log(self, times: TurnTimes) -> None:
        self.stats.turns.append(times)
        if self.latency_log is not None:
            self.latency_log.write(times)

    async def _safe_stop(self) -> None:
        try:
            await self.link.stop_speaking()
        except LinkError as e:
            log.warning("spk stop failed: %s", e)

    # ---------------------------------------------------------------- events

    async def _event_loop(self) -> None:
        while True:
            ev = await self.link.events.get()
            if ev.kind == "FACE":
                self._on_face_event(ev.name)
            elif ev.kind == "HELLO":
                log.info("robot (re)connected: %s", ev.raw)

    def _on_face_event(self, name: str) -> None:
        if name in self.settings.barge_in_events and self._turn_task and not self._turn_task.done():
            self._spawn(self._barge_in(listen=(name == "DOUBLE")))
            return
        if self._busy:
            return
        if name == "DOUBLE":
            self._spawn(self._listen_window(self.settings.double_tap_listen_s, "double"))
        elif self.settings.reactions and name in self.reactions:
            self._spawn(self._react(self.reactions[name]))

    async def _barge_in(self, listen: bool) -> None:
        """Touch during a reply: cut it off, flush the speaker, optionally listen."""
        task = self._turn_task
        if task is None:
            return
        self._barging = True
        task.cancel()
        await asyncio.wait([task])
        self._barging = False
        await self._safe_stop()
        await self._end_thinking()
        self._end_busy(time.monotonic())
        if listen:
            await self._listen_window(self.settings.double_tap_listen_s, "double")
        else:
            self._set_state(State.IDLE)

    async def _listen_window(self, seconds: float, reason: str) -> None:
        self.trigger.open_window(time.monotonic() + seconds, reason)
        self._set_state(State.LISTENING)
        await self._show_listening()

    async def _react(self, reaction: Reaction) -> None:
        self._busy = True
        prev = self.state
        try:
            if reaction.face:
                await self._face(reaction.face)
            line = reaction.say.get(self.session.language) or next(iter(reaction.say.values()), "")
            if not line:
                return
            pcm = await self.tts.synthesize(line, self.session.language)
            self._mute_until = math.inf
            self._set_state(State.SPEAKING)
            end = await self.link.play(pcm, self.settings.playback_timeout_margin_s)
            self._mute_until = end.t_end + self.settings.mute_after_speech_s
        except LinkError as e:
            log.warning("reaction failed: %s", e)
            self._mute_until = time.monotonic() + self.settings.mute_after_speech_s
        finally:
            self._busy = False
            self._set_state(prev if self.trigger.window_open(time.monotonic()) else State.IDLE)

    async def _window_watcher(self) -> None:
        while True:
            await asyncio.sleep(0.1)
            if (self.state in (State.FOLLOW_UP, State.LISTENING) and not self._busy
                    and not self.vad.in_speech and not self.trigger.window_open(time.monotonic())):
                self._set_state(State.IDLE)
