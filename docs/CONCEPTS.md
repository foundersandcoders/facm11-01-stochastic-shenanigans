# Concepts, and where they live

## Context  (`loop.Context`)
Everything the model is told: the system prompt plus the message list. The harness never hides anything from the model elsewhere, so "what did it see?" is always answered by `Context`. Tool output is capped (`MAX_TOOL_OUTPUT_CHARS`) before entering it; that is the first, crude piece of context management. Future work: summarising old turns, dropping stale tool results.

## The agentic loop  (`loop.AgentLoop.run`)
```
call model -> tool calls?  yes: run them, append results, repeat
                           no:  final answer (after sensors) -> return
```
Bounded by `max_steps`. Tool failures are returned to the model as error results rather than crashing. Refusals and truncation (`max_tokens`) raise `HarnessError`. Run with `-v` to watch it.

The *outer* loop (you giving feedback, the draft being revised) is the REPL in `session.py`; each feedback line is just another user message and another `AgentLoop.run`. Slash commands (`commands.py`) are handled by the harness itself and never reach the model.

## Guides  (feedforward, `loop.Guide`) - seam only, none built yet
Steer the model *before* it acts. A guide returns extra text that `Context.render_system()` appends to the system prompt. Candidates: team conventions for acceptance criteria, a testing-strategy template per project, examples of good refinements.

## Sensors  (feedback, `loop.Sensor`) - seam only, none built yet
Inspect the model's answer *after* it acts and return a list of problems. If any, the loop sends them back and the model retries (`max_sensor_retries`). Candidates: "every acceptance criterion is testable", "no criterion contradicts the ticket", "output has all required sections".

## Swapping LLMs  (`llm/`)
The rest of the code speaks `Message`, `ToolSpec`, `ToolCall`, `ToolResult` and the `LLMProvider.complete()` protocol. To add a provider:
1. Write `llm/<name>.py` with a class implementing `complete()`: translate neutral messages to the vendor format and the response back.
2. Register a factory in `PROVIDERS` in `llm/__init__.py`.
3. Select it with `provider = "<name>"` in `[llm]` or `--provider`.

`Message.raw` / `provider` let an adapter keep its native assistant blocks (Claude's thinking blocks must be replayed unchanged). Other providers ignore them, so a history can move between providers.

## Tools via MCP  (`mcp_tools.py`)
Each configured server is connected over stdio or streamable HTTP. Tools are namespaced `<server>__<tool>`, filtered by the read-only policy, and routed back to the right connection on call.
