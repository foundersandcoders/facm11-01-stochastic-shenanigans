"""Combine several tool providers into one, for the agent and the approval gate.

A provider has definitions() -> list of Claude API tool dicts and
call(name, arguments) -> (text, is_error), and may have is_read_only(name).
Providers that are None are skipped. Definitions keep provider order, so the
tool list (part of the cached prompt prefix) is the same on every request.
"""


class CombinedTools:
    def __init__(self, *providers):
        self._providers = [p for p in providers if p is not None]

    def definitions(self):
        return [d for p in self._providers for d in p.definitions()]

    def call(self, name, arguments):
        provider = self._owner(name)
        if provider is None:
            return f"unknown tool {name!r}", True
        return provider.call(name, arguments)

    def is_read_only(self, name):
        provider = self._owner(name)
        is_read_only = getattr(provider, "is_read_only", None)
        return bool(is_read_only and is_read_only(name))

    def _owner(self, name):
        for provider in self._providers:
            if any(d["name"] == name for d in provider.definitions()):
                return provider
        return None
