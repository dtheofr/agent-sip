"""AssistantHandler call loop: hang up after prolonged silence."""

import array
import asyncio
import unittest
from typing import Any

from agent_sip.assistant import IDLE_GOODBYE, AssistantHandler
from agent_sip.config import AudioConfig

SPEECH = [array.array("h", [5000] * 160) for _ in range(5)]
SILENCE: list[array.array] = []


class ScriptedCall:
    """Each recording window (one ``flush_input``) gets the next scripted frame list.

    When the script runs out the caller "hangs up", so a handler that never hangs up
    on its own still ends.
    """

    def __init__(self, windows, metadata=None) -> None:
        self.call_id = "call-abcd1234"
        self.metadata = dict(metadata or {})
        self.active = True
        self.hung_up = False
        self.windows = list(windows)
        self.recorded = 0
        self.played: list[array.array] = []
        self._frames: list[array.array] = []

    async def play(self, pcm: array.array) -> bool:
        self.played.append(pcm)
        return self.active

    def flush_input(self) -> None:
        if not self.windows:
            self.active = False
            self._frames = []
            return
        self.recorded += 1
        self._frames = list(self.windows.pop(0))

    async def read_frame(self, timeout: float = 0.1):
        if self._frames:
            return self._frames.pop(0)
        await asyncio.sleep(0.005)
        return None

    async def hangup(self) -> None:
        self.hung_up = True
        self.active = False


class Transcriber:
    def __init__(self, texts=()) -> None:
        self.texts = list(texts)

    async def transcribe(self, pcm, sample_rate: int = 8000) -> str:
        return self.texts.pop(0) if self.texts else ""


class Synth:
    def __init__(self, fail: bool = False) -> None:
        self.texts: list[str] = []
        self.fail = fail

    async def synthesize(self, text: str) -> array.array:
        self.texts.append(text)
        if self.fail:
            raise RuntimeError("tts down")
        return array.array("h", [1000] * 160)


class Agent:
    def __init__(self) -> None:
        self.heard: list[str] = []

    async def respond(self, text: str) -> str:
        self.heard.append(text)
        return "ok"


class IdleHangupTest(unittest.IsolatedAsyncioTestCase):
    def audio(self, idle_hangup: int = 2) -> AudioConfig:
        return AudioConfig(
            vad="energy",
            barge_in=False,
            earcons=False,
            no_speech_timeout=0.05,
            silence_end=0.03,
            max_record=0.5,
            idle_hangup=idle_hangup,
        )

    async def run_call(self, call, *, idle_hangup=2, texts=(), synth=None, agent=None):
        self.agent = agent or Agent()
        self.synth = synth or Synth()
        handler = AssistantHandler(
            self.audio(idle_hangup), Transcriber(texts), self.synth, lambda c: self.agent
        )
        await asyncio.wait_for(handler.on_call(call), 5)

    async def test_silence_hangs_up_after_goodbye(self):
        call: Any = ScriptedCall([SILENCE] * 5)
        await self.run_call(call)
        self.assertTrue(call.hung_up)
        self.assertEqual(call.recorded, 2)
        self.assertEqual(self.synth.texts, [IDLE_GOODBYE])
        self.assertEqual(len(call.played), 1)

    async def test_speech_resets_the_counter(self):
        windows = [SILENCE, SPEECH, SILENCE, SPEECH, SILENCE, SILENCE, SILENCE]
        call: Any = ScriptedCall(windows)
        await self.run_call(call, texts=["hello", "again"])
        self.assertEqual(self.agent.heard, ["hello", "again"])
        self.assertTrue(call.hung_up)
        self.assertEqual(call.recorded, 6)  # two silent windows after the last speech

    async def test_empty_transcript_counts_as_silence(self):
        call: Any = ScriptedCall([SPEECH] * 5)
        await self.run_call(call, texts=["", ""])
        self.assertTrue(call.hung_up)
        self.assertEqual(call.recorded, 2)
        self.assertEqual(self.agent.heard, [])

    async def test_zero_disables(self):
        call: Any = ScriptedCall([SILENCE] * 4)
        await self.run_call(call, idle_hangup=0)
        self.assertFalse(call.hung_up)
        self.assertEqual(call.recorded, 4)
        self.assertEqual(self.synth.texts, [])

    async def test_tts_failure_still_hangs_up(self):
        call: Any = ScriptedCall([SILENCE] * 5)
        await self.run_call(call, synth=Synth(fail=True))
        self.assertTrue(call.hung_up)
        self.assertEqual(call.played, [])

    async def test_applies_after_reminder_opening(self):
        delivered = []
        metadata = {
            "opening": "[REMINDER] call the dentist",
            "opening_fallback": "call the dentist",
            "on_opening_done": lambda: delivered.append(True),
        }
        call: Any = ScriptedCall([SILENCE] * 5, metadata=metadata)
        await self.run_call(call)
        self.assertEqual(delivered, [True])
        self.assertTrue(call.hung_up)
        self.assertEqual(call.recorded, 2)
        self.assertEqual(self.synth.texts, ["ok", IDLE_GOODBYE])


if __name__ == "__main__":
    unittest.main()
