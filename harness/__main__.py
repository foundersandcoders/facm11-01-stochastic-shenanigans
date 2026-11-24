"""Conversational CLI: `qa_harness`. /exit or Ctrl-D quits."""

import logging
import os
import sys

import anthropic

from dotenv import load_dotenv

from harness.agent import Agent
from harness.mcp import build_toolbox


def main():
    load_dotenv()  # reads ANTHROPIC_API_KEY and MCP credentials from the repo's .env
    logging.basicConfig(level=logging.WARNING, format="[%(name)s] %(message)s")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("[error] ANTHROPIC_API_KEY is not set. Add it to .env (see .env.example).", file=sys.stderr)
        sys.exit(1)
    toolbox = build_toolbox()  # None when no MCP server is configured
    if toolbox is None:
        print(
            "[mcp] no integrations configured; set JIRA_* / DISCORD_TOKEN in .env",
            file=sys.stderr,
        )
    else:
        print(f"[mcp] tools: {sorted(d['name'] for d in toolbox.definitions())}", file=sys.stderr)
    try:
        agent = Agent(tools=toolbox)
        while True:
            try:
                prompt = input("\n> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if prompt == "/exit":
                break
            if prompt:
                try:
                    agent.run(prompt, on_text=lambda t: print(t, end="", flush=True))
                except anthropic.APIError as exc:  # bad key, rate limit, network...
                    print(f"\n[error] {type(exc).__name__}: {exc}", file=sys.stderr)
                print()
    finally:
        if toolbox:
            toolbox.close()


if __name__ == "__main__":
    main()
