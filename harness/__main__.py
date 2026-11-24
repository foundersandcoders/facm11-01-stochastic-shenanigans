"""Conversational CLI: `qa_harness`. /exit or Ctrl-D quits."""

import logging
import sys

from dotenv import load_dotenv

from harness.agent import Agent
from harness.mcp import build_toolbox


def main():
    load_dotenv()  # reads ANTHROPIC_API_KEY and MCP credentials from the repo's .env
    logging.basicConfig(level=logging.WARNING, format="[%(name)s] %(message)s")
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
                agent.run(prompt, on_text=lambda t: print(t, end="", flush=True))
                print()
    finally:
        if toolbox:
            toolbox.close()


if __name__ == "__main__":
    main()
