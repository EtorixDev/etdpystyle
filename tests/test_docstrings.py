from __future__ import annotations

import pytest

from etdpystyle import ALL_RULES, DOCSTRING_RULES, Severity, check_source


def doc_diagnostics(source: str, select: str | frozenset[str] = DOCSTRING_RULES, *, short_function_lines: int = 0):
    return check_source(source, select=select, short_function_lines=short_function_lines)


def codes(source: str, select: str | frozenset[str] = DOCSTRING_RULES, *, short_function_lines: int = 0) -> list[str]:
    return [diagnostic.code for diagnostic in doc_diagnostics(source, select, short_function_lines=short_function_lines)]


def test_all_rules_are_selected_by_default_and_explicit_selection_is_supported() -> None:
    source = "def public(value: int) -> int:\n    return value\n"

    assert {diagnostic.code for diagnostic in check_source(source)} == {"ETD101"}
    assert check_source(source, select="ETD001, etd002") == []
    assert ALL_RULES

    with pytest.raises(ValueError, match="unknown rule code: ETD999"):
        check_source(source, select=["ETD999"])


def test_missing_public_docstrings_are_warnings_and_private_or_nested_symbols_are_ignored() -> None:
    source = """\
def public() -> None:
    def nested() -> None:
        pass

def _private() -> None:
    pass

class Public:
    def method(self) -> None:
        pass

class _Private:
    pass
"""

    diagnostics = doc_diagnostics(source, "ETD101")

    assert [diagnostic.message for diagnostic in diagnostics] == ["public callable 'public' has no docstring.", "public class 'Public' has no docstring.", "public callable 'method' has no docstring."]
    assert all(diagnostic.severity is Severity.WARNING for diagnostic in diagnostics)
    assert "warning ETD101" in str(diagnostics[0])


def test_separator_is_required_for_arguments_or_attributes_and_optional_otherwise() -> None:
    missing = '''\
def convert(value: str) -> int:
    """Convert a value.

    #### Arguments
    - value: `str` — The value to convert.

    #### Returns
    - `int` — The result.
    """
    return 1
'''

    unnecessary = '''\
def value() -> int:
    """---
    Get a value.

    #### Returns
    - `int` — The value.
    """
    return 1
'''

    valid = missing.replace('"""Convert', '"""---\n    Convert')

    assert codes(missing, "ETD102") == ["ETD102"]
    assert doc_diagnostics(unnecessary, "ETD102") == []
    assert doc_diagnostics(valid) == []


def test_separator_must_be_exact_and_first() -> None:
    spaced = '''\
def convert(value: str) -> None:
    """
    ---
    Convert a value.

    #### Arguments
    - value: `str` — The value to convert.
    """
'''

    misplaced = '''\
def value() -> None:
    """Get a value.
    ---
    """
'''

    optional_on_next_line = '''\
def value() -> None:
    """
    ---
    Get a value.
    """
'''

    assert codes(spaced, "ETD102") == ["ETD102"]
    assert codes(misplaced, "ETD102") == ["ETD102", "ETD102"]
    assert codes(optional_on_next_line, "ETD102") == ["ETD102"]


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ('def value() -> None:\n    """"""\n', "explanatory summary"),
        ('def value() -> None:\n    """Get a value"""\n', "summaries must end"),
        ('def value() -> None:\n    """Get a value.\n    #### Returns\n    - `int` — A value.\n    """\n', "preceded by an empty line"),
        ('def value() -> None:\n    """Get a value.\n\n    #### Unknown\n    - Something.\n    """\n', "unknown or misplaced"),
        ('def value() -> None:\n    """Get a value.\n\n    #### Raises\n    - `ValueError` when invalid.\n\n    #### Returns\n    - `int` — A value.\n    """\n', "required order"),
        ('def value() -> None:\n    """Get a value.\n\n    #### Returns\n    invalid\n    """\n', "invalid Returns entry"),
        ('def value() -> None:\n    """Get a value.\n\n    #### Returns\n    - `int` — A value\n    """\n', "must end with punctuation"),
        ('def value() -> None:\n    """Get a value.\n\n    #### Example\n    print(value)\n    """\n', "fenced Python code block"),
    ],
)
def test_structural_docstring_errors_are_reported(source: str, message: str) -> None:
    diagnostics = doc_diagnostics(source, "ETD103")

    assert any(message in diagnostic.message for diagnostic in diagnostics)


def test_headings_inside_example_code_fences_are_not_parsed_as_sections() -> None:
    source = '''\
def example() -> None:
    """Show an example.

    #### Example
    ```python
    text = "#### Returns"
    ```
    """
'''

    assert doc_diagnostics(source, "ETD103") == []


def test_argument_names_and_order_must_match_the_signature() -> None:
    source = '''\
def convert(first: str, /, second: int, *values: float, flag: bool, **options: object) -> None:
    """---
    Convert values.

    #### Arguments
    - second: `int` — The second value.
    """
'''

    diagnostic = doc_diagnostics(source, "ETD104")[0]

    assert diagnostic.severity is Severity.ERROR
    assert "('first', 'second', '*values', 'flag', '**options')" in diagnostic.message


def test_arguments_are_required_only_when_the_callable_has_parameters() -> None:
    missing = 'def convert(value: str) -> None:\n    """Convert a value."""\n'
    no_parameters = 'def value() -> None:\n    """Get a value."""\n'
    unnecessary = 'def value() -> None:\n    """---\n    Get a value.\n\n    #### Arguments\n    """\n'

    assert codes(missing, "ETD104") == ["ETD104"]
    assert doc_diagnostics(no_parameters, "ETD104") == []
    assert codes(unnecessary, "ETD104") == ["ETD104"]


def test_argument_type_and_default_mismatches_are_warnings() -> None:
    source = '''\
def convert(first: str, second: int = 2, symbolic: object = DEFAULT, *values: float, flag: bool = False, **options: object) -> None:
    """---
    Convert values.

    #### Arguments
    - first: `str` — The first value.
    - second: `str = 2` — The second value.
    - symbolic: `object = OTHER` — A symbolic value.
    - *values: `float` — Additional values.
    - flag: `bool = False` — Whether conversion is enabled.
    - **options: `object` — Additional options.
    """
'''

    diagnostic = doc_diagnostics(source, "ETD104")[0]

    assert diagnostic.severity is Severity.WARNING
    assert "second: 'str = 2' != 'int = 2'" in diagnostic.message


def test_matching_argument_types_ignore_unannotated_parameters_and_method_receivers() -> None:
    source = '''\
class Example:
    """An example."""

    def convert(self, value, mode: str = "fast", *, flag: bool = True) -> None:
        """---
        Convert a value.

        #### Arguments
        - value: `object` — The value to convert.
        - mode: `str = "fast"` — The conversion mode.
        - flag: `bool = True` — Whether conversion is enabled.
        """
'''

    assert doc_diagnostics(source, "ETD104") == []


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ('def value() -> int:\n    """Get a value."""\n    return 1\n', "Returns section"),
        ('def value():\n    """Get a value."""\n    return 1\n', "Returns section"),
        ('def values():\n    """Get values."""\n    yield 1\n', "Yields section"),
    ],
)
def test_returns_and_yields_are_inferred(source: str, message: str) -> None:
    assert message in doc_diagnostics(source, "ETD105")[0].message


def test_return_section_mismatches_are_detected() -> None:
    both = '''\
def values():
    """Get values.

    #### Returns
    - `int` — A value.

    #### Yields
    - `int` — A value.
    """
    yield 1
'''

    unnecessary = '''\
def action() -> None:
    """Perform an action.

    #### Returns
    - `None` — Nothing.
    """
'''

    assert "both Returns and Yields" in doc_diagnostics(both, "ETD105")[0].message
    assert doc_diagnostics(unnecessary, "ETD105")[0].severity is Severity.WARNING


def test_explicit_raises_are_warning_level_and_checked_by_name() -> None:
    missing = 'def action() -> None:\n    """Perform an action."""\n    raise ValueError\n'

    mismatch = '''\
def action() -> None:
    """Perform an action.

    #### Raises
    - `TypeError` when the value is invalid.
    """
    raise ValueError()
'''

    reraises = 'def action() -> None:\n    """Perform an action."""\n    try:\n        pass\n    except Exception:\n        raise\n'

    assert all(doc_diagnostics(source, "ETD106")[0].severity is Severity.WARNING for source in (missing, mismatch, reraises))
    assert "ValueError" in doc_diagnostics(mismatch, "ETD106")[0].message


def test_direct_and_helper_state_mutations_warn_without_updates() -> None:
    source = '''\
class Example:
    """An example."""

    def update(self) -> None:
        """Update the example."""
        self._helper()

    def _helper(self) -> None:
        self.items.append(1)
'''

    diagnostic = doc_diagnostics(source, "ETD107")[0]

    assert diagnostic.severity is Severity.WARNING
    assert "self.items" in diagnostic.message


def test_updates_support_assignments_deletion_setattr_and_class_state() -> None:
    source = '''\
class Example:
    """An example."""

    def update(self) -> None:
        """Update the example."""
        self.value = 1
        self.count: int = 1
        self.count += 1
        del self.value
        setattr(self, "name", "value")
        cls = type(self)
        cls.shared = 1
'''

    message = doc_diagnostics(source, "ETD107")[0].message

    assert "self.count" in message
    assert "self.name" in message
    assert "self.value" in message


def test_class_inventories_and_initializer_raises_are_checked() -> None:
    source = '''\
class Example:
    """---
    An example.

    #### Attributes
    - wrong: `str` — The wrong attribute.

    #### Properties
    - wrong: `str` — The wrong property.

    #### Methods
    - `wrong()` — The wrong method.

    #### Raises
    - `TypeError` when initialization fails.
    """

    value: str

    def __init__(self) -> None:
        self.inferred = 1
        raise ValueError

    @property
    def result(self) -> str:
        """Get the result."""
        return self.value

    def run(self) -> None:
        """Run the example."""
'''

    diagnostics = doc_diagnostics(source, {"ETD106", "ETD108", "ETD109"})

    assert [diagnostic.code for diagnostic in diagnostics] == ["ETD108", "ETD108", "ETD109", "ETD106"]
    assert diagnostics[0].severity is Severity.ERROR
    assert diagnostics[-1].severity is Severity.WARNING


def test_inferred_only_class_attribute_mismatches_are_warnings() -> None:
    source = '''\
class Example:
    """An example."""

    def __init__(self) -> None:
        self.value = 1
'''

    diagnostic = doc_diagnostics(source, "ETD109")[0]

    assert diagnostic.severity is Severity.WARNING


def test_classvar_and_private_attributes_are_not_part_of_the_public_inventory() -> None:
    source = '''\
class Example:
    """An example."""

    shared: ClassVar[int] = 1
    qualified: typing.ClassVar[int] = 1
    _private: int
'''

    assert doc_diagnostics(source, "ETD109") == []


def test_initializer_raises_can_be_documented_on_the_class() -> None:
    source = '''\
class Example:
    """An example.

    #### Raises
    - `ValueError` when initialization fails.
    """

    def __init__(self) -> None:
        raise ValueError
'''

    assert doc_diagnostics(source, "ETD106") == []


def test_duplicate_sections_and_nested_bullet_punctuation_are_checked() -> None:
    source = '''\
def action() -> None:
    """Perform an action.

    #### Updates
    - Update the value.
        - Explain the update

    #### Updates
    - Update it again.
    """
'''

    messages = [diagnostic.message for diagnostic in doc_diagnostics(source, "ETD103")]

    assert any("nested Updates bullets" in message for message in messages)
    assert any("duplicate Updates section" in message for message in messages)
    assert doc_diagnostics(source, "ETD107") == []


def test_punctuated_nested_bullets_pass() -> None:
    source = '''\
def action() -> None:
    """Perform an action.

    #### Updates
    - Update the value.
        - Explain the update.
    """
'''

    assert doc_diagnostics(source, "ETD103") == []


def test_non_structural_rules_tolerate_malformed_section_entries() -> None:
    source = '''\
def action(value: str) -> None:
    """---
    Perform an action.

    #### Arguments
    malformed
    """
'''

    assert codes(source, "ETD104") == ["ETD104"]


@pytest.mark.parametrize("annotation", ["typing.NoReturn", "typing.Never", "None"])
def test_non_value_return_annotations_do_not_require_returns(annotation: str) -> None:
    source = f'def action() -> {annotation}:\n    """Perform an action."""\n    raise RuntimeError\n'

    assert doc_diagnostics(source, "ETD105") == []


def test_nested_definitions_do_not_affect_outer_return_or_raise_inference() -> None:
    source = '''\
def action() -> None:
    """Perform an action."""

    def nested() -> int:
        raise ValueError
        return 1

    callback = lambda: 1

    class Nested:
        pass
'''

    assert doc_diagnostics(source, {"ETD105", "ETD106"}) == []


def test_subscript_mutation_and_dotted_exceptions_are_detected() -> None:
    source = '''\
class Example:
    """An example."""

    def update(self) -> None:
        """Update the example."""
        self.values[0] = 1
        raise errors.UpdateError
'''

    diagnostics = doc_diagnostics(source, {"ETD106", "ETD107"})

    assert [diagnostic.code for diagnostic in diagnostics] == ["ETD106", "ETD107"]
    assert "self.values" in diagnostics[1].message


def test_local_annotations_and_mutator_calls_are_not_state_mutations() -> None:
    source = '''\
class Example:
    """An example."""

    def action(self) -> None:
        """Perform an action."""
        value: int = 1
        values = []
        values.append(value)
        del value
        self.external()
'''

    assert doc_diagnostics(source, "ETD107") == []


def test_explicit_function_raises_can_be_fully_documented() -> None:
    source = '''\
def action() -> None:
    """Perform an action.

    #### Raises
    - `ValueError` when the action fails.
    """
    raise ValueError
'''

    assert doc_diagnostics(source, "ETD106") == []


def test_matching_class_inventories_pass_and_private_inferred_attributes_are_ignored() -> None:
    source = '''\
class Example:
    """---
    An example.

    #### Attributes
    - value: `str` — The public value.

    #### Properties
    - result: `str` — The result.

    #### Methods
    - `run()` — Run the example.
    """

    value: str

    def __init__(self) -> None:
        self._private = 1

    @property
    def result(self) -> str:
        """Get the result."""
        return self.value

    @result.setter
    def result(self, value: str) -> None:
        self.value = value

    def run(self) -> None:
        """Run the example."""
'''

    assert doc_diagnostics(source, {"ETD108", "ETD109"}) == []


def test_initializer_raise_without_class_raises_is_a_warning() -> None:
    source = '''\
class Example:
    """An example."""

    def __init__(self) -> None:
        raise ValueError
'''

    diagnostic = doc_diagnostics(source, "ETD106")[0]

    assert diagnostic.severity is Severity.WARNING
    assert "initializer" in diagnostic.message


def test_async_public_callables_are_checked() -> None:
    source = 'async def action(value: str) -> str:\n    """Perform an action."""\n    return value\n'

    assert set(codes(source, {"ETD104", "ETD105"})) == {"ETD104", "ETD105"}


def test_short_functions_may_use_one_line_docstrings_by_default() -> None:
    source = '''\
def convert(value: str) -> int:
    """Convert a string to an integer."""
    return int(value)
'''

    assert check_source(source, select=DOCSTRING_RULES) == []
    assert set(codes(source, {"ETD104", "ETD105"}, short_function_lines=0)) == {"ETD104", "ETD105"}
    assert check_source('def marker() -> None:\n    """Marker function."""\n', select=DOCSTRING_RULES) == []


def test_short_function_threshold_is_configurable_and_ignores_comments_and_blank_lines() -> None:
    source = '''\
def convert(value: str) -> int:
    """Convert a string to an integer."""
    # Conversion is intentionally explicit.

    value = value.strip()
    parsed = int(value)
    if parsed < 0:
        raise ValueError
    parsed += 1
    parsed -= 1
    return parsed
'''

    assert set(codes(source, {"ETD104", "ETD105", "ETD106"}, short_function_lines=5)) == {"ETD104", "ETD105", "ETD106"}
    assert doc_diagnostics(source, {"ETD104", "ETD105", "ETD106"}, short_function_lines=7) == []


def test_short_methods_and_initializers_do_not_require_updates_or_raises_sections() -> None:
    method = '''\
class Example:
    """An example."""

    def update(self) -> None:
        """Update the example."""
        self.value = 1
'''

    initializer = '''\
class Example:
    """An example."""

    def __init__(self) -> None:
        raise ValueError
'''

    assert doc_diagnostics(method, "ETD107", short_function_lines=5) == []
    assert codes(method, "ETD107", short_function_lines=0) == ["ETD107"]
    assert doc_diagnostics(initializer, "ETD106", short_function_lines=5) == []
    assert codes(initializer, "ETD106", short_function_lines=0) == ["ETD106"]


def test_short_functions_still_validate_sections_they_include() -> None:
    source = '''\
def convert(value: str) -> int:
    """---
    Convert a string to an integer.

    #### Arguments
    - wrong: `str` — The wrong argument.
    """
    return int(value)
'''

    assert codes(source, "ETD104", short_function_lines=5) == ["ETD104"]


def test_multiline_docstring_descriptions_start_after_the_opening_delimiter() -> None:
    one_line = 'def value() -> int:\n    """Get a value."""\n    return 1\n'

    multiline = '''\
def value() -> int:
    """
    Get a value.
    """
    return 1
'''

    optional_separator = '''\
def value() -> int:
    """---
    Get a value.
    """
    return 1
'''

    inline_description = '''\
def value() -> int:
    """Get a value.
    More information.
    """
    return 1
'''

    single_quoted_inline_description = """\
def value() -> int:
    '''Get a value.
    More information.
    '''
    return 1
"""

    assert doc_diagnostics(one_line, "ETD102") == []
    assert doc_diagnostics(multiline, "ETD102") == []
    assert doc_diagnostics(optional_separator, "ETD102") == []
    assert codes(inline_description, "ETD102") == ["ETD102"]
    assert codes(single_quoted_inline_description, "ETD102") == ["ETD102"]


def test_negative_short_function_thresholds_are_rejected() -> None:
    with pytest.raises(ValueError, match="greater than or equal to zero"):
        check_source("value = 1\n", short_function_lines=-1)


def test_private_file_function_and_class_settings_default_to_skipping() -> None:
    source = '''\
def public() -> None:
    pass

def _private() -> None:
    pass

class Public:
    """A public class."""

    def _private(self) -> None:
        pass

class _Private:
    pass
'''

    assert check_source(source, path="package/_module.py", select="ETD101") == []
    assert [diagnostic.message for diagnostic in check_source(source, path="package/__init__.py", select="ETD101")] == ["public callable 'public' has no docstring."]
    assert [diagnostic.message for diagnostic in check_source(source, path="package/__main__.py", select="ETD101")] == ["public callable 'public' has no docstring."]
    assert [diagnostic.message for diagnostic in check_source(source, select="ETD101", skip_private_functions=False)] == ["public callable 'public' has no docstring.", "public callable '_private' has no docstring.", "public callable '_private' has no docstring."]
    assert [diagnostic.message for diagnostic in check_source(source, select="ETD101", skip_private_classes=False)] == ["public callable 'public' has no docstring.", "public class '_Private' has no docstring."]
    assert check_source(source, path="package/_module.py", select="ETD101", skip_private_files=False)


def test_method_and_property_inventories_are_order_independent_but_reject_duplicates() -> None:
    source = '''\
class Example:
    """
    An example.

    #### Properties
    - second: `str` — The second property.
    - first: `str` — The first property.

    #### Methods
    - `second_method()` — Run second.
    - `first_method()` — Run first.
    """

    @property
    def first(self) -> str:
        """Get the first property."""
        return "first"

    @property
    def second(self) -> str:
        """Get the second property."""
        return "second"

    def first_method(self) -> None:
        """Run first."""

    def second_method(self) -> None:
        """Run second."""
'''

    duplicate = source.replace("- `first_method()` — Run first.", "- `second_method()` — Run second again.")

    assert doc_diagnostics(source, "ETD108") == []
    assert codes(duplicate, "ETD108") == ["ETD108"]


def test_inferred_attributes_preserve_source_order() -> None:
    source = '''\
class Example:
    """---
    An example.

    #### Attributes
    - first: `str` — The first value.
    - second: `str` — The second value.
    - third: `str` — The third value.
    """

    def __init__(self) -> None:
        self.first = "first"
        self.second = "second"
        self.first = "updated"
        self.third = "third"
'''

    assert doc_diagnostics(source, "ETD109") == []


@pytest.mark.parametrize("base", ["TypedDict", "typing.TypedDict"])
def test_typed_dict_keys_are_not_class_attributes(base: str) -> None:
    source = f'''\
class Metadata({base}):
    """Known metadata options."""

    PAGE_TITLE: str
    PAGE_DESCRIPTION: str
'''

    assert doc_diagnostics(source, "ETD109") == []


def test_wrapped_entries_and_nested_bullets_are_parsed_as_logical_lines() -> None:
    source = '''\
def configure(value: str) -> str:
    """---
    Configure a value.

    #### Arguments
    - value: `str` — The value to configure across a deliberately wrapped
        description line.

    #### Returns
    - The configured value across another deliberately wrapped
        description line.

    #### Updates
    - Update the configured value:
        - Preserve nested details across a deliberately wrapped
            description line.
    """
    return value
'''

    unpunctuated = source.replace('description line.\n    """', 'description line\n    """')
    lazy = source.replace("        description line.\n\n    #### Returns", "    description line.\n\n    #### Returns")

    assert doc_diagnostics(source, "ETD103") == []
    assert [diagnostic.message for diagnostic in doc_diagnostics(unpunctuated, "ETD103")] == ["nested Updates bullets must end with punctuation."]
    assert [diagnostic.message for diagnostic in doc_diagnostics(lazy, "ETD103")] == ["wrapped bullet continuations must be indented."]


def test_orphaned_nested_bullets_and_malformed_logical_entries_are_rejected() -> None:
    source = '''\
def action() -> None:
    """
    Perform an action.

    #### Arguments
        - An orphaned nested bullet.
    - malformed
    """
'''

    assert [diagnostic.message for diagnostic in doc_diagnostics(source, "ETD103")] == ["invalid Arguments entry format.", "invalid Arguments entry format."]


@pytest.mark.parametrize("base", ["Enum", "enum.IntFlag"])
def test_enum_member_inventories_are_validated(base: str) -> None:
    source = f'''\
class State({base}):
    """
    Processing state.

    #### Members
    - `READY` — Processing can begin.
    - `WAITING` — Processing is waiting.
    """

    READY = 1
    WAITING: int = 2
'''

    mismatch = source.replace("- `WAITING` — Processing is waiting.\n", "- `OTHER` — Another state.\n")

    assert doc_diagnostics(source, {"ETD103", "ETD110"}) == []
    assert codes(mismatch, "ETD110") == ["ETD110"]


def test_members_sections_are_rejected_on_non_enum_classes() -> None:
    source = '''\
class State:
    """
    Processing state.

    #### Members
    - `READY` — Processing can begin.
    """

    READY = 1
'''

    diagnostic = doc_diagnostics(source, "ETD110")[0]

    assert diagnostic.message == "Members sections are only valid for enum classes."
    assert doc_diagnostics('class State:\n    """Processing state."""\n', "ETD110") == []


def test_dunder_callables_are_checked_but_initializers_and_private_callables_are_skipped() -> None:
    source = '''\
def __module_hook__() -> None:
    pass

def _private() -> None:
    pass

class Example:
    """
    An example.

    #### Methods
    - `run()` — Run the example.
    """

    def __init__(self) -> None:
        pass

    def __str__(self) -> str:
        return "example"

    def _private(self) -> None:
        pass

    def run(self) -> None:
        """Run the example."""
'''

    diagnostics = doc_diagnostics(source, {"ETD101", "ETD108"})

    assert [diagnostic.message for diagnostic in diagnostics] == ["public callable '__module_hook__' has no docstring.", "public callable '__str__' has no docstring."]


def test_dunder_docstrings_receive_callable_validation() -> None:
    source = '''\
class Example:
    """An example."""

    def __call__(self, value: str) -> str:
        """Call the example."""
        value = value.strip()
        return value
'''

    assert set(codes(source, {"ETD104", "ETD105"})) == {"ETD104", "ETD105"}
