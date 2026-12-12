"""Check the environment variables the harness needs, before it starts.

The constants below are every variable the harness reads (collected from the
codebase). check() runs on the loading screen:

- REQUIRED variables must be set. If one is missing, or still holds the
  example value from .env.example (e.g. "sk-ant-..."), the harness stops
  and lists them (see ui.show_env_problems).
- INTEGRATIONS are optional, but each needs a complete set of variables for
  one of its auth modes. A half-filled mode doesn't stop the harness; the
  Session box says which variables that integration is missing.
- OPTIONAL variables only change defaults; they're listed for reference.
"""

import os
from dataclasses import dataclass, field

from harness.mcp.jira import AUTH_MODES as JIRA_AUTH_MODES

REQUIRED = {
    "ANTHROPIC_API_KEY": "your Claude API key (console.anthropic.com)",
}

# Integration -> {auth mode: variables that mode needs}. Jira's modes come from
# harness/mcp/jira.py, so the check and the connection can't disagree.
INTEGRATIONS = {
    "Jira": JIRA_AUTH_MODES,
    "Discord": {"bot token": ("DISCORD_TOKEN",)},
    "Context7": {"api key": ("CONTEXT7_API_KEY",)},  # free account: context7.com/dashboard
}

OPTIONAL = {
    "JIRA_MCP_COMMAND": "command that starts the Jira MCP server (default: uvx mcp-atlassian)",
    "DISCORD_MCP_COMMAND": "command that starts the Discord MCP server (default: npx -y mcp-discord)",
    "CONTEXT7_MCP_COMMAND": "command that starts the Context7 MCP server (default: npx -y @upstash/context7-mcp@4.9.9)",
    "QA_HARNESS_CACHE_DIR": "where tool results are cached (default: $XDG_CACHE_HOME/qa_harness/cache)",
    "QA_HARNESS_CACHE": "off: don't cache tool results",
    "QA_HARNESS_DEPENDENCY_WATCHER": "how new packages and MCP servers are found (default: default)",
    "QA_HARNESS_MUTATION_RUNNER": "which mutation tester mutation_report uses (default: stryker)",
    "QA_HARNESS_PAIRWISE_GENERATOR": "which generator generate_pairwise uses (default: covertable)",
    "QA_HARNESS_REFERENCE_SOURCE": "where skills' reference documents come from (default: local, docs/reference/)",
    "QA_HARNESS_DOCS_PREWARM": "1: look up docs for new integrations at start-up (spends Context7 calls)",
    "QA_HARNESS_THEME": "colour theme: a bundled name or a .yaml file",
    "QA_HARNESS_LOG_DIR": "where MCP server logs go",
    "QA_HARNESS_TRACE_DIR": "where trace files go",
    "QA_HARNESS_TRACE_RETENTION_DAYS": "how long trace files are kept (default 30)",
    "SKILLS_MAX_WORDS_SIZE": "maximum words per skill body (default 1000)",
    "QA_HARNESS_AUTOSTART": "off: terminals in the repo don't start qa_harness",
    "QA_HARNESS_TERMINAL_THEME": "off: terminals in the repo keep their own colours",
}


@dataclass
class Report:
    missing: list = field(default_factory=list)  # [(name, what it is)] required and not set
    placeholders: list = field(default_factory=list)  # [name] required but still the example value
    incomplete: list = field(default_factory=list)  # [(integration, mode, [missing names])]

    @property
    def missing_names(self):
        """Every required variable to add to .env (unset or still the example value)."""
        return [name for name, _what in self.missing] + list(self.placeholders)

    @property
    def ok(self):
        """Can the harness start? (Incomplete integrations don't stop it.)"""
        return not self.missing and not self.placeholders


def check(env=None):
    env = os.environ if env is None else env
    report = Report()
    for name, what in REQUIRED.items():
        value = (env.get(name) or "").strip()
        if not value:
            report.missing.append((name, what))
        elif value.endswith("..."):  # e.g. "sk-ant-..." copied from .env.example
            report.placeholders.append(name)
    for integration, modes in INTEGRATIONS.items():
        if any(all(env.get(key) for key in keys) for keys in modes.values()):
            continue  # one complete mode: it connects
        for mode, keys in modes.items():
            gaps = [key for key in keys if not env.get(key)]
            if 0 < len(gaps) < len(keys):  # started but not finished
                report.incomplete.append((integration, mode, gaps))
    return report
