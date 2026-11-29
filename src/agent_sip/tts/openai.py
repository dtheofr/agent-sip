"""TTS through any OpenAI-shaped /audio/speech endpoint (stdlib only)."""

import array
import asyncio
import json

from ..audio import decode_audio_bytes
from ..config import TtsConfig
from ..http_utils import post


class OpenAISynthesizer:
    def __init__(self, cfg: TtsConfig) -> None:
        self.cfg = cfg

    def _request(self, text: str) -> array.array:
        payload = {
            "model": self.cfg.model,
            "voice": self.cfg.voice,
            "input": text,
            "response_format": self.cfg.response_format,
        }
        payload.update(self.cfg.extra)  # custom params win
        data = post(
            self.cfg.base_url.rstrip("/") + "/audio/speech",
            json.dumps(payload).encode(),
            "application/json",
            timeout=self.cfg.timeout,
            label="TTS",
            api_key=self.cfg.api_key,
        )
        return decode_audio_bytes(data, self.cfg.pcm_sample_rate)

    async def synthesize(self, text: str) -> array.array:
        # HTTP + decoding/resampling run in a thread so the SIP/RTP loop is never stalled
        return await asyncio.to_thread(self._request, text)
