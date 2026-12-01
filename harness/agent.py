"""Agentic loop: prompt in, streamed output out, tools run until the model stops.

Tools come from an optional provider with two methods, so the loop knows nothing
about where they live (MCP, local functions, ...):
    definitions() -> list of Claude API tool dicts
    call(name, arguments) -> (text, is_error)
"""

import anthropic

MODEL = "claude-opus-5-5"
MAX_STEPS = 25  # model calls per user prompt; guards against runaway tool loops


class Agent:
    def __init__(self, tools=None, system=None):
        self.client = anthropic.Anthropic()
        self.messages = []
        self.tools = tools
        self.system = system

    def set_system(self, system):
        """Replace the system prompt (e.g. skills after a persona change). History is
        kept; the next call re-reads it at full price once, then caching resumes."""
        self.system = system

    def run(self, prompt, on_text):
        """Run one user turn and return why it stopped: the API's stop_reason
        ("end_turn", "max_tokens", ...) or "max_steps" if the tool loop hit
        MAX_STEPS. On failure the history is rolled back, then re-raised."""
        checkpoint = len(self.messages)
        try:
            return self._run(prompt, on_text)
        except BaseException:
            del self.messages[checkpoint:]
            raise

    def _run(self, prompt, on_text):
        self.messages.append({"role": "user", "content": prompt})
        definitions = self.tools.definitions() if self.tools else []
        extra = {"tools": definitions} if definitions else {}
        if self.system:
            extra["system"] = self.system

        for _ in range(MAX_STEPS):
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

            # Keep the whole content (thinking blocks included), not just the text.
            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason != "tool_use":
                return response.stop_reason
            self.messages.append({"role": "user", "content": self._run_tools(response)})
        return "max_steps"

    def _run_tools(self, response):
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            text, is_error = self.tools.call(block.name, block.input)
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": text,
                    "is_error": is_error,
                }
            )
        return results
