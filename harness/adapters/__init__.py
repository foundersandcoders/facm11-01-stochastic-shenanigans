"""Adapters: the places where the harness runs code for a QA framework.

Each area has one protocol and a default implementation, so a later tool is a new
class, not a rewrite (docs/specs/qa-frameworks-plan.md, "Approach"). Every adapter
comes from one factory:

    from harness import adapters
    references = adapters.get("references")

get() picks the implementation named by the area's environment variable (default:
the default implementation), then wraps it in the cache when the area has a cache
policy and caching is on. An implementation only needs `name` and `version`; both
go into every cache key, so switching or upgrading one never returns the other's
results.

    area         variable                       default   cached
    references   QA_HARNESS_REFERENCE_SOURCE    local     no (files already on disk)
    dependencies QA_HARNESS_DEPENDENCY_WATCHER  default   no ("already seen" is state)
    pairwise     QA_HARNESS_PAIRWISE_GENERATOR  covertable yes, by model, seed and strength
    mutation     QA_HARNESS_MUTATION_RUNNER     stryker   yes, by file contents, until they change
"""

import os
from dataclasses import dataclass, field
from typing import Callable

from harness.adapters import mutation
from harness.adapters.dependencies import DefaultWatcher
from harness.adapters.pairwise import CovertableGenerator
from harness.adapters.references import LocalReferences
from harness.cache import DiskCache, cache_enabled, make_key


@dataclass(frozen=True)
class Policy:
    """Which methods of an area's adapter are cached, and how.

    methods: {method name: days to keep, or None to keep until the inputs change}.
    key_inputs(method, args, kwargs): what identifies a call, as JSON-able data.
      Default: the arguments. Local work (mutation runs) passes file contents here,
      not paths, so editing a file makes a new key.
    encode / decode: result <-> JSON-able value (default: as is).
    """

    methods: dict
    key_inputs: Callable | None = None
    encode: Callable = field(default=lambda result: result)
    decode: Callable = field(default=lambda value: value)


@dataclass(frozen=True)
class Area:
    variable: str
    default: str
    implementations: dict  # name -> class (called with no arguments)
    policy: Policy | None = None


AREAS = {
    "references": Area("QA_HARNESS_REFERENCE_SOURCE", "local", {"local": LocalReferences}),
    "dependencies": Area("QA_HARNESS_DEPENDENCY_WATCHER", "default", {"default": DefaultWatcher}),
    "pairwise": Area("QA_HARNESS_PAIRWISE_GENERATOR", "covertable", {"covertable": CovertableGenerator}, Policy({"generate": None})),
    "mutation": Area(
        "QA_HARNESS_MUTATION_RUNNER",
        "stryker",
        {"stryker": mutation.StrykerRunner},
        Policy(
            {"run": None},  # kept until the code, tests, config or lockfile change
            key_inputs=mutation.key_inputs,
            encode=lambda report: report.to_dict(),
            decode=mutation.MutationReport.from_dict,
        ),
    ),
}


class CachedAdapter:
    """Wraps an implementation; methods in the policy are served from the cache.

    Exceptions propagate and nothing is stored, so errors are never cached.
    Everything else (attributes, other methods) goes straight to the implementation.
    """

    def __init__(self, implementation, cache, policy, namespace):
        self._impl = implementation
        self._cache = cache
        self._policy = policy
        self._namespace = namespace
        self.last_call_cached = False

    def __getattr__(self, name):
        attribute = getattr(self._impl, name)
        if name not in self._policy.methods:
            return attribute

        def cached(*args, **kwargs):
            policy = self._policy
            inputs = (
                policy.key_inputs(name, args, kwargs)
                if policy.key_inputs
                else {"args": list(args), "kwargs": kwargs}
            )
            key = make_key(self._impl.name, self._impl.version, name, inputs)
            hit = self._cache.get(self._namespace, key)
            if hit is not None and "result" in hit:
                self.last_call_cached = True
                return policy.decode(hit["result"])
            self.last_call_cached = False
            result = attribute(*args, **kwargs)
            self._cache.put(
                self._namespace,
                key,
                {"result": policy.encode(result)},
                policy.methods[name],
                implementation=self._impl.name,
                version=self._impl.version,
                method=name,
                inputs=inputs,
            )
            return result

        return cached


def get(area, cache=None, env=None):
    """The adapter for `area`, cached when its policy allows. Raises ValueError for
    an unknown area or implementation name."""
    env = os.environ if env is None else env
    if area not in AREAS:
        raise ValueError(f"unknown adapter area {area!r}; known: {', '.join(sorted(AREAS))}")
    spec = AREAS[area]
    choice = (env.get(spec.variable) or spec.default).strip()
    if choice not in spec.implementations:
        raise ValueError(
            f"{spec.variable}={choice!r} is not an implementation of {area}; "
            f"choose one of: {', '.join(sorted(spec.implementations))}"
        )
    implementation = spec.implementations[choice]()
    if spec.policy is None or not cache_enabled(env):
        return implementation
    return CachedAdapter(implementation, cache or DiskCache(), spec.policy, area)
