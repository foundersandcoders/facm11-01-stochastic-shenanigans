"""Conversational CLI: `qa_harness` (or `python -m harness`).

Like `claude`, it always opens an interactive conversation. Any arguments are
sent as the first message:
    qa_harness
    qa_harness "What is 2 + 2?"
"""

import sys

from harness.agent import Agent


def _print(text: str) -> None:
    print(text, end="", flush=True)


def _ask(agent: Agent, prompt: str) -> None:
    try:
        agent.run(prompt, on_text=_print)
    except KeyboardInterrupt:
        print("\n[interrupted]", end="")
    print()


def main() -> None:
    agent = Agent()
    print("qa_harness — /reset clears history, /exit or Ctrl-D quits.")

    first = " ".join(sys.argv[1:]).strip()
    if first:
        print(f"\n> {first}")
        _ask(agent, first)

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
        _ask(agent, prompt)


if __name__ == "__main__":
    main()
