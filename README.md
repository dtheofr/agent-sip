# agent-sip

[![CI](https://github.com/dtheofr/agent-sip/actions/workflows/ci.yml/badge.svg)](https://github.com/dtheofr/agent-sip/actions/workflows/ci.yml)
[![Version](https://img.shields.io/github/v/release/dtheofr/agent-sip?label=version&sort=semver)](https://github.com/dtheofr/agent-sip/releases)
[![License](https://img.shields.io/github/license/dtheofr/agent-sip)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)

Talk to one or many AI agents from a phone (e.g. an analog phone behind a Linksys/ATA) through SIP.

Pipeline (target): `phone ⇄ SIP/RTP ⇄ STT → Agent → TTS ⇄ phone`

| Package            | Status  | Role |
|--------------------|---------|------|
| `agent_sip.sip`    | working | SIP signalling + RTP (G.711 µ-law), multi-call, no app logic |
| `agent_sip.audio`  | working | 8 kHz PCM helpers: load/save, beep, silence-based recorder |
| `agent_sip.stt`    | working | `Transcriber` protocol + remote OpenAI-shaped client (`[stt]` config); local faster-whisper possible later |
| `agent_sip.tts`    | working | `Synthesizer` protocol + OpenAI-shaped `/audio/speech` client (`[tts]` config) |
| `agent_sip.agent`  | working | `Agent` protocol + OpenAI-shaped `/chat/completions` client (`[llm]`, system prompt in `prompts/system.md`) |
| `agent_sip.assistant` | working | Main handler: listen → STT → agent → TTS, history per call |

`examples/echo.py` is a demo handler (listen → STT → TTS → repeat until hangup).

Pure standard library (Python ≥ 3.11). `ffmpeg` is only needed if the TTS returns something other than wav/pcm.

## Quick start

```sh
# edit config.toml: [[phones]], [stt], [tts] (needs reachable STT and TTS servers)
make run          # creates .venv, config.toml (from config.example.toml), starts the server
make test         # unit + loopback call-flow tests
make help
```

Open UDP 5060 (SIP) and the RTP range (default 10000–10100) in your firewall, and point
the phone/ATA's SIP proxy/dial plan at this machine.

## Versioning

The package version is defined once in `src/agent_sip/__init__.py` (`__version__`) and read
dynamically by `pyproject.toml`; `agent-sip --version` prints it. Releases follow
[Semantic Versioning](https://semver.org/). To release, move the changelog entries to the
new version, bump `__version__` to a stable `X.Y.Z`, and push to `main`. Once CI passes, the
release workflow creates the `vX.Y.Z` tag and GitHub Release, attaches the built distribution
and deploys that commit. Development versions (`.dev`, pre-releases) are skipped.
User-visible changes are recorded in `CHANGELOG.md`.

## Configuration

`config.toml` (see `config.example.toml`), overridden by env vars
`AGENT_SIP_<SECTION>_<KEY>`, e.g. `AGENT_SIP_SIP_PORT=5080`. Sections nest, so an env var is the
dotted subsection path joined with `_`: `[tools.web]` -> `AGENT_SIP_TOOLS_WEB_TAVILY_API_KEY`,
`[db]` -> `AGENT_SIP_DB_PATH`.
`sip.local_ip` is auto-detected when empty.
`[stt]` and `[tts]` accept an `extra` table of custom parameters merged into the request
(form fields for STT, JSON body for TTS), e.g. `extra = { speed = 1.1 }`; via env, pass JSON:
`AGENT_SIP_TTS_EXTRA='{"speed":1.1}'`.
Web tool settings live under `[tools.web]` and reminder settings under `[tools.reminders]`.
`[db]` sets the SQLite path shared by stateful features (kept outside the tracked tree).
Phones are declared as repeated `[[phones]]` tables (name, ip, port, user); these are TOML-only.

## Writing your own behaviour

The SIP layer never needs changes: subclass `CallHandler`.

```python
from agent_sip.sip import Call, CallHandler, SipServer

class MyHandler(CallHandler):
    async def on_call(self, call: Call):
        await call.play(pcm)                      # 8 kHz mono int16 array('h')
        pcm_in, heard = await record_until_silence(call)
        ...
```

`on_call` runs per call, concurrently; it is cancelled on remote hangup and the call is
hung up when it returns. `SipServer.originate("name")` rings a phone declared in `[[phones]]` (not exposed in the CLI).
Incoming calls from a declared phone's IP get `call.phone = "name"`.

Limitations: UDP only, no auth/registration, PCMU only, no 200-OK retransmission timers
(see [Roadmap](#roadmap)).

## Roadmap

Ordered by expected value. Nothing here is scheduled: a topic starts when an issue is
opened for it, and that issue carries the plan and the PR checklist.

- **Latency.** Measure first: log `stt_ms`, `llm_ttft_ms`, `tts_ms` and `first_audio_ms`
  per turn, and add a `make simulate` that plays a WAV through the real STT, LLM and TTS.
  Then stream chat completions (SSE, via `_http.stream_sse`), cut the reply into sentences
  and synthesise them one by one into a queue, so playback starts while the rest is still
  being generated. Optionally, a local STT (faster-whisper) as an optional extra.
- **SIP robustness.** Retransmit the 200 OK on T1/T2 timers until the ACK arrives
  (RFC 3261 §13.3.1.4). DTMF (RFC 2833 `telephone-event`, exposed as `Call.dtmf`), which
  unlocks keypad features. Symmetric RTP latching on the actual packet source. A loopback
  harness that drops and duplicates packets. REGISTER and authentication are not planned
  while the phone sits behind an ATA on the LAN.
- **Sessions and memory.** Bound the per-call LLM history (sliding window) first. Then a
  `sessions` table (new migration): resume the conversation if the phone calls back within
  a few minutes, otherwise keep an LLM-written summary from the last call. A `forget` tool
  to clear it.
- **Small debt.** Close the DNS-rebinding window in `fetch_url` (connect to the checked IP
  and send the `Host` header), and move the SIP settings out of `agent_sip.config` so the
  `sip` package stays extractable.

## Contributing

`main` is protected: changes land through a pull request with at least one approval and green
CI. See [`CONTRIBUTING.md`](CONTRIBUTING.md) for setup, commit conventions and the review
process, and [`SECURITY.md`](SECURITY.md) to report a vulnerability privately.

## License

Released under the [Apache-2.0](LICENSE) license.
