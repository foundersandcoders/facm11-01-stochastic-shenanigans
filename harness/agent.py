"""Minimal agentic loop: prompt in, streamed output out. No tools yet."""

import anthropic

MODEL = "claude-opus-5-5"


class Agent:
    def __init__(self):
        self.client = anthropic.Anthropic()
        self.messages = []

    def run(self, prompt, on_text):
        self.messages.append({"role": "user", "content": prompt})

        with self.client.messages.stream(
            model=MODEL, max_tokens=64000, messages=self.messages
        ) as stream:
            for text in stream.text_stream:
                on_text(text)
            response = stream.get_final_message()

        # Keep the whole content (thinking blocks included), not just the text.
        self.messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "end_turn":
            print(f"\n[stopped: {response.stop_reason}]")
