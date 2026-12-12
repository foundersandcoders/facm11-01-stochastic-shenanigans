"""Property-based tests (Hypothesis) where inputs vary: skill headers, list and
name rules, and the cache key."""

import string

from hypothesis import given
from hypothesis import strategies as st

from harness.cache import make_key
from harness.skills.convention import LIST_SEPARATOR, MAX_NAME_LENGTH, name_problem, parse, parse_list

word = st.text(alphabet=string.ascii_lowercase + string.digits, min_size=1, max_size=8)
name = st.lists(word, min_size=1, max_size=5).map("-".join)


@given(st.lists(word, min_size=1, max_size=6))
def test_parse_list_round_trips_well_formed_lists(items):
    assert parse_list(LIST_SEPARATOR.join(items)) == (tuple(items), None)


@given(st.text(max_size=40))
def test_parse_list_either_parses_or_explains(value):
    items, problem = parse_list(value)
    assert (problem is None) or (items == ())
    if problem is None and value:
        assert LIST_SEPARATOR.join(items) == value


@given(name)
def test_hyphenated_lowercase_names_are_valid_up_to_the_limit(candidate):
    problem = name_problem(candidate)
    assert (problem is None) == (len(candidate) <= MAX_NAME_LENGTH)


@given(st.text(min_size=1, max_size=20).filter(lambda s: any(c not in string.ascii_lowercase + string.digits + "-" for c in s)))
def test_names_with_other_characters_are_rejected(candidate):
    assert name_problem(candidate) is not None


@given(name, st.text(alphabet=string.ascii_letters + " ,.", min_size=1, max_size=80).map(str.strip).filter(bool),
       st.text(max_size=200))
def test_skill_headers_parse_back_to_what_was_written(skill, description, body):
    # Names are quoted: unquoted, YAML reads an all-digit name such as 0 as a number
    # (found by Hypothesis; the convention then reports a missing name).
    text = f'---\nname: "{skill}"\ndescription: "{description}"\n---\n{body}'
    frontmatter, parsed_body = parse(text)
    assert frontmatter == {"name": skill, "description": description}
    assert parsed_body == body.strip()


json_value = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(max_size=10),
    lambda children: st.lists(children, max_size=3) | st.dictionaries(st.text(max_size=5), children, max_size=3),
    max_leaves=10,
)


@given(st.text(max_size=20), st.dictionaries(st.text(max_size=5), json_value, max_size=5))
def test_cache_keys_ignore_dict_order(tool, arguments):
    reordered = dict(reversed(list(arguments.items())))
    assert make_key(tool, arguments) == make_key(tool, reordered)


@given(st.text(max_size=20), json_value, json_value)
def test_different_arguments_give_different_keys(tool, a, b):
    assert (make_key(tool, a) == make_key(tool, b)) == (a == b)
