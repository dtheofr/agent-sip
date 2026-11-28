import array
from typing import Protocol


class Synthesizer(Protocol):
    """Turns text into 8 kHz mono PCM, ready for ``Call.play``.

    The OpenAI-compatible HTTP implementation (base_url, api_key, model, voice) is
    :class:`~agent_sip.tts.openai.OpenAISynthesizer`; resampling to 8 kHz happens there.
    """

    async def synthesize(self, text: str) -> array.array: ...
