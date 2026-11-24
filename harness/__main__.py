"""Conversational CLI: `qa_harness`. /exit or Ctrl-D quits."""

from dotenv import load_dotenv

from harness.agent import Agent
from harness.mcp import build_toolbox


def main():
    load_dotenv()  # reads ANTHROPIC_API_KEY and MCP credentials from the repo's .env
    toolbox = build_toolbox()  # None when no MCP server is configured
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
