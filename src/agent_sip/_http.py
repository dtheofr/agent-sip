"""Shared blocking HTTP helpers for the OpenAI-shaped clients (stdlib only).

Every function blocks: call it through ``asyncio.to_thread`` so the SIP/RTP loop never
stalls. An HTTP error status becomes ``RuntimeError("<label> HTTP <code>: <body[:200]>")``;
network errors (``URLError``, timeouts) propagate unchanged.
"""

import io
import json
import urllib.error
import urllib.request
import uuid
from collections.abc import Generator
from typing import Any


def _headers(content_type: str, api_key: str, extra: dict[str, str] | None) -> dict[str, str]:
    headers = {"Content-Type": content_type}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if extra:
        headers.update(extra)
    return headers


def _open(req: urllib.request.Request, timeout: float, label: str):
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        try:
            detail = e.read()[:200]
        finally:
            e.close()
        raise RuntimeError(f"{label} HTTP {e.code}: {detail!r}") from e


def post(
    url: str,
    body: bytes,
    content_type: str,
    *,
    timeout: float,
    label: str,
    api_key: str = "",
    headers: dict[str, str] | None = None,
) -> bytes:
    """POST ``body`` and return the raw response body."""
    req = urllib.request.Request(url, body, _headers(content_type, api_key, headers))
    with _open(req, timeout, label) as resp:
        return resp.read()


def post_json(
    url: str,
    payload: Any,
    *,
    timeout: float,
    label: str,
    api_key: str = "",
    headers: dict[str, str] | None = None,
) -> Any:
    """POST ``payload`` as JSON and return the decoded JSON response."""
    raw = post(
        url,
        json.dumps(payload).encode(),
        "application/json",
        timeout=timeout,
        label=label,
        api_key=api_key,
        headers=headers,
    )
    return json.loads(raw)


def encode_multipart(
    fields: dict[str, str], filename: str, data: bytes, file_type: str
) -> tuple[bytes, str]:
    """Return ``(body, content_type)`` for form ``fields`` plus one file part named ``file``."""
    boundary = uuid.uuid4().hex
    out = io.BytesIO()
    for k, v in fields.items():
        out.write(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        )
    out.write(
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
        f'filename="{filename}"\r\nContent-Type: {file_type}\r\n\r\n'.encode()
    )
    out.write(data + f"\r\n--{boundary}--\r\n".encode())
    return out.getvalue(), f"multipart/form-data; boundary={boundary}"


def post_multipart(
    url: str,
    fields: dict[str, str],
    filename: str,
    data: bytes,
    file_type: str,
    *,
    timeout: float,
    label: str,
    api_key: str = "",
) -> Any:
    """POST a multipart form with one file and return the decoded JSON response."""
    body, ctype = encode_multipart(fields, filename, data, file_type)
    return json.loads(post(url, body, ctype, timeout=timeout, label=label, api_key=api_key))


def stream_sse(
    url: str,
    payload: Any,
    *,
    timeout: float,
    label: str,
    api_key: str = "",
    headers: dict[str, str] | None = None,
) -> Generator[str, None, None]:
    """POST ``payload`` as JSON and yield the ``data`` of each server-sent event.

    Multi-line data is joined with ``\\n``; comments and other fields are skipped. The
    stream ends at EOF or at the OpenAI ``[DONE]`` sentinel. The request is sent on the
    first ``next()``, and the connection closes when the generator is exhausted or closed.
    """
    req = urllib.request.Request(
        url,
        json.dumps(payload).encode(),
        _headers("application/json", api_key, {"Accept": "text/event-stream", **(headers or {})}),
    )
    with _open(req, timeout, label) as resp:
        data: list[str] = []
        for raw in resp:
            line = raw.decode("utf-8").rstrip("\r\n")
            if not line:
                if data:
                    event = "\n".join(data)
                    data = []
                    if event == "[DONE]":
                        return
                    yield event
                continue
            field, _, value = line.partition(":")
            if field == "data":
                data.append(value.removeprefix(" "))
        if data and (event := "\n".join(data)) != "[DONE]":
            yield event
