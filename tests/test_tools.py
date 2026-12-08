from harness.tools import CombinedTools


class Provider:
    def __init__(self, *names, read_only=()):
        self.names = names
        self.read_only = set(read_only)
        self.calls = []

    def definitions(self):
        return [{"name": n, "description": "", "input_schema": {"type": "object"}} for n in self.names]

    def call(self, name, arguments):
        self.calls.append((name, arguments))
        return f"{name} ran", False

    def is_read_only(self, name):
        return name in self.read_only


class NoReadOnlyInfo:
    def definitions(self):
        return [{"name": "x", "description": "", "input_schema": {"type": "object"}}]

    def call(self, name, arguments):
        return "x ran", False


def test_definitions_keep_provider_order():
    combined = CombinedTools(Provider("load_skill", "load_template"), Provider("jira__get"))

    assert [d["name"] for d in combined.definitions()] == ["load_skill", "load_template", "jira__get"]


def test_none_providers_are_skipped():
    combined = CombinedTools(None, Provider("a"), None)

    assert [d["name"] for d in combined.definitions()] == ["a"]
    assert CombinedTools(None, None).definitions() == []


def test_calls_are_routed_by_name():
    skills, mcp = Provider("load_skill"), Provider("jira__get")
    combined = CombinedTools(skills, mcp)

    assert combined.call("jira__get", {"k": 1}) == ("jira__get ran", False)
    assert combined.call("load_skill", {"name": "s"}) == ("load_skill ran", False)
    assert mcp.calls == [("jira__get", {"k": 1})]
    assert skills.calls == [("load_skill", {"name": "s"})]


def test_unknown_tool_is_an_error():
    assert CombinedTools(Provider("a")).call("b", {}) == ("unknown tool 'b'", True)


def test_read_only_comes_from_the_owning_provider():
    combined = CombinedTools(Provider("load_skill", read_only={"load_skill"}), Provider("jira__create"))

    assert combined.is_read_only("load_skill")
    assert not combined.is_read_only("jira__create")
    assert not combined.is_read_only("unknown")


def test_providers_without_read_only_info_count_as_writes():
    assert not CombinedTools(NoReadOnlyInfo()).is_read_only("x")


class PerCall(Provider):
    def is_read_only_call(self, name, arguments):
        return arguments.get("command") == "git status"

    def refusal(self, name, arguments):
        return "no" if arguments.get("command") == "git push" else None


def test_per_call_read_only_and_refusal_come_from_the_owning_provider():
    combined = CombinedTools(Provider("read_file", read_only={"read_file"}), PerCall("bash"))
    assert combined.is_read_only_call("bash", {"command": "git status"})
    assert not combined.is_read_only_call("bash", {"command": "ls"})
    assert combined.is_read_only_call("read_file", {})  # falls back to is_read_only
    assert combined.refusal("bash", {"command": "git push"}) == "no"
    assert combined.refusal("read_file", {"path": "x"}) is None
    assert combined.refusal("unknown", {}) is None
