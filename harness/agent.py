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
    def __init__(self, tools=None):
        self.client = anthropic.Anthropic()
        self.messages = []
        self.tools = tools

    def run(self, prompt, on_text):
        """Run one user turn. On failure the history is rolled back, then re-raised."""
        checkpoint = len(self.messages)
        try:
            self._run(prompt, on_text)
        except BaseException:
            del self.messages[checkpoint:]
            raise

    def _run(self, prompt, on_text):
        self.messages.append({"role": "user", "content": prompt})
        definitions = self.tools.definitions() if self.tools else []
        extra = {"tools": definitions} if definitions else {}

        for _ in range(MAX_STEPS):
            with self.client.messages.stream(
                model=MODEL, max_tokens=64000, messages=self.messages, **extra
            ) as stream:
                for text in stream.text_stream:
                    on_text(text)
                response = stream.get_final_message()

            # Keep the whole content (thinking blocks included), not just the text.
            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason != "tool_use":
                break
            self.messages.append({"role": "user", "content": self._run_tools(response)})
        else:
            print(f"\n[stopped: reached {MAX_STEPS} steps]")
            return

        if response.stop_reason != "end_turn":
            print(f"\n[stopped: {response.stop_reason}]")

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
