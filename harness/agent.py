"""Minimal agentic loop: prompt in, streamed output out. No tools yet."""

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import anthropic

MODEL = "claude-opus-5-5"
TRACE_DIR = Path(__file__).resolve().parent.parent / "traces"


class Agent:
    def __init__(self):
        self.client = anthropic.Anthropic()
        self.messages = []
        # One JSONL trace file per session; one line per turn.
        TRACE_DIR.mkdir(exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.trace_path = TRACE_DIR / f"{stamp}.jsonl"

    def run(self, prompt, on_text):
        self.messages.append({"role": "user", "content": prompt})
        start = time.monotonic()

        with self.client.messages.stream(
            model=MODEL, max_tokens=64000, messages=self.messages
        ) as stream:
            for text in stream.text_stream:
                on_text(text)
            response = stream.get_final_message()
            request_id = stream.request_id

        # Keep the whole content (thinking blocks included), not just the text.
        self.messages.append({"role": "assistant", "content": response.content})

        self._trace(prompt, response, request_id, time.monotonic() - start)

        if response.stop_reason != "end_turn":
            print(f"\n[stopped: {response.stop_reason}]")

    def _trace(self, prompt, response, request_id, latency_s):
        record = {
            "time": datetime.now(timezone.utc).isoformat(),
            "turn": len(self.messages) // 2,
            "request_id": request_id,
            "model": response.model,
            "latency_ms": round(latency_s * 1000),
            "stop_reason": response.stop_reason,
            "usage": response.usage.model_dump(exclude_none=True),
            "prompt": prompt,
            "content": [b.model_dump(exclude_none=True) for b in response.content],
        }
        with self.trace_path.open("a") as f:
            f.write(json.dumps(record) + "\n")
