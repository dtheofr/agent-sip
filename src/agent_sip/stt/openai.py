"""Remote STT through any OpenAI-shaped /audio/transcriptions endpoint (stdlib only)."""

import array
import asyncio
import io
import json
import wave

from ..config import SttConfig
from ..http_utils import post_multipart


def pcm_to_wav(pcm: array.array, sample_rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


class OpenAITranscriber:
    def __init__(self, cfg: SttConfig) -> None:
        self.cfg = cfg

    def _request(self, wav: bytes) -> str:
        fields = {"model": self.cfg.model, "response_format": "json"}
        if self.cfg.language:
            fields["language"] = self.cfg.language
        for k, v in self.cfg.extra.items():
            fields[k] = (
                json.dumps(v)
                if isinstance(v, (dict, list))
                else str(v).lower()
                if isinstance(v, bool)
                else str(v)
            )
        data = post_multipart(
            self.cfg.base_url.rstrip("/") + "/audio/transcriptions",
            fields,
            "audio.wav",
            wav,
            "audio/wav",
            timeout=self.cfg.timeout,
            label="STT",
            api_key=self.cfg.api_key,
        )
        return data["text"].strip()

    async def transcribe(self, pcm: array.array, sample_rate: int = 8000) -> str:
        # blocking HTTP runs in a thread so the SIP/RTP loop is never stalled
        return await asyncio.to_thread(self._request, pcm_to_wav(pcm, sample_rate))
