"""Interactive REPL: `python -m harness` (or `harness` once installed).

Pass a prompt as arguments for a single one-shot run instead:
    python -m harness "What is 2 + 2?"
"""

import sys

from harness.agent import Agent


def _print(text: str) -> None:
    print(text, end="", flush=True)


def main() -> None:
    agent = Agent()

    if len(sys.argv) > 1:
        agent.run(" ".join(sys.argv[1:]), on_text=_print)
        print()
        return

    print("Agent ready. /reset clears history, /exit or Ctrl-D quits.")
    while True:
        try:
            prompt = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not prompt:
            continue
        if prompt in ("/exit", "/quit"):
            break
        if prompt == "/reset":
            agent.reset()
            print("History cleared.")
            continue
        agent.run(prompt, on_text=_print)
        print()


if __name__ == "__main__":
    main()
