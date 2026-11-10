"""TOML config. Lookup order: --config, ./qa-harness.toml, ~/.config/qa-harness/config.toml.

Strings may reference environment variables as ${NAME}, so secrets stay out of the file.
"""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_PATHS = [Path("qa-harness.toml"), Path.home() / ".config" / "qa-harness" / "config.toml"]


class ConfigError(ValueError):
    pass


@dataclass
class LLMConfig:
    provider: str = "anthropic"
    options: dict[str, Any] = field(default_factory=dict)  # model, effort, max_tokens, ...


@dataclass
class McpServerConfig:
    name: str
    # stdio transport
    command: str | None = None
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    # streamable-http transport
    url: str | None = None
    headers: dict[str, str] = field(default_factory=dict)
    # which tools the model may use
    expose: str = "read_only"  # "read_only" | "all"
    allow: list[str] = field(default_factory=list)  # extra tool names to expose
    deny: list[str] = field(default_factory=list)  # tool names to hide


@dataclass
class Config:
    llm: LLMConfig = field(default_factory=LLMConfig)
    servers: dict[str, McpServerConfig] = field(default_factory=dict)
    output_dir: Path = Path("qa-output")


_VAR = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _expand(value: Any, where: str) -> Any:
    if isinstance(value, str):

        def sub(m: re.Match[str]) -> str:
            name = m.group(1)
            if name not in os.environ:
                raise ConfigError(f"{where}: environment variable ${{{name}}} is not set")
            return os.environ[name]

        return _VAR.sub(sub, value)
    if isinstance(value, list):
        return [_expand(v, where) for v in value]
    if isinstance(value, dict):
        return {k: _expand(v, where) for k, v in value.items()}
    return value


def parse(data: dict[str, Any]) -> Config:
    llm_raw = dict(data.get("llm", {}))
    llm = LLMConfig(provider=llm_raw.pop("provider", "anthropic"), options=llm_raw)

    servers: dict[str, McpServerConfig] = {}
    for name, raw in data.get("mcp", {}).items():
        raw = _expand(raw, f"[mcp.{name}]")
        unknown = set(raw) - {"command", "args", "env", "url", "headers", "expose", "allow", "deny"}
        if unknown:
            raise ConfigError(f"[mcp.{name}]: unknown keys {sorted(unknown)}")
        server = McpServerConfig(name=name, **raw)
        if bool(server.command) == bool(server.url):
            raise ConfigError(f"[mcp.{name}]: set exactly one of `command` (stdio) or `url` (http)")
        if server.expose not in ("read_only", "all"):
            raise ConfigError(f"[mcp.{name}]: expose must be 'read_only' or 'all'")
        servers[name] = server

    output_dir = Path(data.get("output_dir", "qa-output"))
    return Config(llm=llm, servers=servers, output_dir=output_dir)


def load(path: Path | None = None) -> Config:
    candidates = [path] if path else DEFAULT_PATHS
    for p in candidates:
        if p and p.is_file():
            with p.open("rb") as f:
                return parse(tomllib.load(f))
    if path:
        raise ConfigError(f"Config file not found: {path}")
    return Config()
