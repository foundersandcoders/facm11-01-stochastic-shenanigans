"""Agentic loop: prompt in, streamed output out, tools run until the model stops.

Tools come from an optional provider with two methods, so the loop knows nothing
about where they live (MCP, local functions, ...):
    definitions() -> list of Claude API tool dicts
    call(name, arguments) -> (text, is_error)
"""

import time

import anthropic

from harness.trace import NullTracer

MODEL = "claude-opus-5-5"
MAX_STEPS = 25  # model calls per user prompt; guards against runaway tool loops


class Agent:
    def __init__(self, tools=None, system=None, tracer=None):
        self.client = anthropic.Anthropic()
        self.messages = []
        self.tools = tools
        self.system = system  # persona prompt (+ skills); fixed for the agent's lifetime
        self.tracer = tracer or NullTracer()  # see harness/trace.py

    def run(self, prompt, on_text):
        """Run one user turn and return why it stopped: the API's stop_reason
        ("end_turn", "max_tokens", ...) or "max_steps" if the tool loop hit
        MAX_STEPS. On failure the history is rolled back, then re-raised."""
        checkpoint = len(self.messages)
        self.tracer.event("turn_start", prompt=prompt)
        try:
            stop = self._run(prompt, on_text)
        except BaseException as exc:
            self.tracer.error("agent.run", exc)
            del self.messages[checkpoint:]
            raise
        self.tracer.event("turn_end", stop_reason=stop)
        return stop

    def _run(self, prompt, on_text):
        self.messages.append({"role": "user", "content": prompt})
        definitions = self.tools.definitions() if self.tools else []
        extra = {"tools": definitions} if definitions else {}
        if self.system:
            extra["system"] = self.system

        for step in range(1, MAX_STEPS + 1):
            started = time.monotonic()
            with self.client.messages.stream(
                model=MODEL,
                max_tokens=64000,
                messages=self.messages,
                # Automatic caching of the growing conversation; system blocks carry
                # their own breakpoint. See docs/context-engineering.md.
                cache_control={"type": "ephemeral"},
                **extra,
            ) as stream:
                for text in stream.text_stream:
                    on_text(text)
                response = stream.get_final_message()
            self.tracer.event(
                "model_response",
                step=step,
                stop_reason=response.stop_reason,
                usage=getattr(response, "usage", None),
                duration_ms=_ms_since(started),
                content=response.content,
            )

            # Keep the whole content (thinking blocks included), not just the text.
            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason != "tool_use":
                return response.stop_reason
            self.messages.append({"role": "user", "content": self._run_tools(response, step)})
        return "max_steps"

    def _run_tools(self, response, step):
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            started = time.monotonic()
            try:
                text, is_error = self.tools.call(block.name, block.input)
            except BaseException as exc:
                self.tracer.error(f"tool {block.name}", exc)
                raise
            self.tracer.event(
                "tool_call",
                step=step,
                name=block.name,
                arguments=block.input,
                result=text,
                is_error=is_error,
                duration_ms=_ms_since(started),
            )
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": text,
                    "is_error": is_error,
                }
            )
        return results


def _ms_since(started):
    return round((time.monotonic() - started) * 1000)
