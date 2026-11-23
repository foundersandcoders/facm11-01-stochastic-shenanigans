"""Conversational CLI: `qa_harness`. /exit or Ctrl-D quits."""

from harness.agent import Agent


def main():
    agent = Agent()
    while True:
        try:
            prompt = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if prompt == "/exit":
            break
        if prompt:
            agent.run(prompt, on_text=lambda t: print(t, end="", flush=True))
            print()


if __name__ == "__main__":
    main()
