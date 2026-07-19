from __future__ import annotations

import ast
import inspect
import re
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from .diagnostics import Severity, Violation

_CALLABLE_SECTIONS = ("Arguments", "Returns", "Yields", "Updates", "Raises", "Example")
_CLASS_SECTIONS = ("Attributes", "Members", "Properties", "Methods", "Raises", "Example")
_SECTION_PATTERN = re.compile(r"^#### (?P<name>[A-Za-z]+)$")
_NAMED_ENTRY_PATTERN = re.compile(r"^- (?P<name>\*{0,2}[A-Za-z_]\w*): `(?P<type>[^`]+)` — (?P<description>.+)$")
_METHOD_ENTRY_PATTERN = re.compile(r"^- `(?P<name>[A-Za-z_]\w*)\(\)` — (?P<description>.+)$")
_MEMBER_ENTRY_PATTERN = re.compile(r"^- `(?P<name>[A-Za-z_]\w*)` — (?P<description>.+)$")
_RETURN_ENTRY_PATTERN = re.compile(r"^- (?P<description>.+)$")
_RAISE_ENTRY_PATTERN = re.compile(r"^- `(?P<name>[^`]+)` when (?P<description>.+)$")
_UPDATE_ENTRY_PATTERN = re.compile(r"^- (?P<description>.+)$")
_MUTATOR_NAMES = frozenset({"add", "append", "clear", "discard", "extend", "insert", "pop", "remove", "reverse", "setdefault", "sort", "update"})


@dataclass(frozen=True, slots=True)
class _Section:
    name: str
    line: int
    content: tuple[tuple[int, str], ...]


@dataclass(frozen=True, slots=True)
class _ParsedDocstring:
    line: int
    summary: tuple[str, ...]
    sections: dict[str, _Section]
    has_separator: bool


@dataclass(frozen=True, slots=True)
class _BodyFacts:
    returns_value: bool
    yields_value: bool
    raised: frozenset[str]
    has_unknown_raise: bool
    mutations: tuple[str, ...]
    helper_calls: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _LogicalEntry:
    line: int
    text: str
    nested: tuple[tuple[int, str], ...]


def _diagnostic(path: str, line: int, code: str, message: str, *, severity: Severity = Severity.ERROR) -> Violation:
    return Violation(path, line, code, message, severity)


def _is_private_file(path: str) -> bool:
    stem = Path(path).stem

    return stem.startswith("_") and not stem.startswith("__")


def _is_dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


def _is_private_name(name: str) -> bool:
    return name.startswith("_") and not _is_dunder(name)


def _docstring_expression(node: ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) -> ast.Expr | None:
    first = node.body[0]

    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
        return first

    return None


def _function_implementation_lines(source: str, node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    expression = _docstring_expression(node)
    statements = node.body[1:] if expression is not None else node.body

    if not statements:
        return 0

    start = statements[0].lineno
    end = statements[-1].end_lineno or statements[-1].lineno

    return sum(bool(line.strip()) and not line.lstrip().startswith("#") for line in source.splitlines()[start - 1 : end])


def _parse_docstring(source: str, node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef, *, path: str, select: frozenset[str]) -> tuple[_ParsedDocstring | None, list[Violation]]:
    expression = _docstring_expression(node)

    if expression is None:
        return None, []

    constant = cast(ast.Constant, expression.value)
    raw_docstring = cast(str, constant.value)
    lines = inspect.cleandoc(raw_docstring).splitlines()
    literal = ast.get_source_segment(source, expression.value) or ""
    literal_lines = literal.lstrip().splitlines()
    opening_line = literal_lines[0] if literal_lines else ""
    delimiter_positions = tuple(position for delimiter in ('"""', "'''") if (position := opening_line.find(delimiter)) >= 0)
    opening_delimiter = min(delimiter_positions) if delimiter_positions else -1
    opening_content = opening_line[opening_delimiter + 3 :].strip() if opening_delimiter >= 0 else ""
    is_multiline = (expression.end_lineno or expression.lineno) > expression.lineno
    has_separator = bool(lines and lines[0] == "---")
    content_offset = 1 if has_separator else 0
    content_lines = lines[content_offset:]
    section_starts: list[tuple[int, str]] = []
    sections: dict[str, _Section] = {}
    diagnostics: list[Violation] = []
    in_fence = False

    for index, line in enumerate(content_lines):
        stripped = line.strip()

        if stripped.startswith("```"):
            in_fence = not in_fence

            continue

        if in_fence:
            continue

        match = _SECTION_PATTERN.fullmatch(stripped)

        if match is not None:
            section_starts.append((index, match.group("name")))

            if "ETD103" in select and (index == 0 or content_lines[index - 1].strip()):
                diagnostics.append(_diagnostic(path, expression.lineno + content_offset + index, "ETD103", f"the {match.group('name')} section must be preceded by an empty line."))

    first_section = section_starts[0][0] if section_starts else len(content_lines)
    summary = tuple(line for line in content_lines[:first_section] if line.strip())

    for position, (start, name) in enumerate(section_starts):
        end = section_starts[position + 1][0] if position + 1 < len(section_starts) else len(content_lines)
        line_number = expression.lineno + content_offset + start
        content = tuple((expression.lineno + content_offset + index, content_lines[index]) for index in range(start + 1, end))

        if name in sections:
            if "ETD103" in select:
                diagnostics.append(_diagnostic(path, line_number, "ETD103", f"duplicate {name} section."))

            continue

        sections[name] = _Section(name, line_number, content)

    needs_separator = "Arguments" in sections or "Attributes" in sections
    exact_separator = literal.lstrip().startswith('"""---')

    if "ETD102" in select:
        if needs_separator and not exact_separator:
            diagnostics.append(_diagnostic(path, expression.lineno, "ETD102", 'docstrings with an Arguments or Attributes section must begin with """---.'))
        elif has_separator and not exact_separator:
            diagnostics.append(_diagnostic(path, expression.lineno, "ETD102", 'the --- separator must immediately follow the opening """.'))

        if is_multiline and not needs_separator and opening_content not in {"", "---"}:
            diagnostics.append(_diagnostic(path, expression.lineno, "ETD102", "multiline docstring descriptions must begin on the line after the opening delimiter."))

        if any(line.strip() == "---" for line in content_lines):
            diagnostics.append(_diagnostic(path, expression.lineno, "ETD102", "the --- separator must be the first docstring content."))

    return _ParsedDocstring(expression.lineno, summary, sections, has_separator), diagnostics


def _ends_with_punctuation(value: str) -> bool:
    return value.rstrip().endswith((".", "!", "?", ":"))


def _logical_entries(section: _Section) -> tuple[list[_LogicalEntry], list[int], list[int]]:
    entries: list[_LogicalEntry] = []
    invalid_lines: list[int] = []
    lazy_continuation_lines: list[int] = []
    entry_line: int | None = None
    entry_parts: list[str] = []
    nested_parts: list[tuple[int, list[str]]] = []
    active_nested: int | None = None

    def finish_entry() -> None:
        nonlocal entry_line, entry_parts, nested_parts, active_nested

        if entry_line is not None:
            nested = tuple((line, " ".join(parts)) for line, parts in nested_parts)
            entries.append(_LogicalEntry(entry_line, " ".join(entry_parts), nested))

        entry_line = None
        entry_parts = []
        nested_parts = []
        active_nested = None

    for line_number, raw_line in section.content:
        line = raw_line.rstrip()

        if not line:
            continue

        if line.startswith("- "):
            finish_entry()
            entry_line = line_number
            entry_parts = [line]

            continue

        if line.startswith("    - "):
            if entry_line is None:
                invalid_lines.append(line_number)

                continue

            nested_parts.append((line_number, [line.strip()]))
            active_nested = len(nested_parts) - 1

            continue

        if line[0].isspace() and entry_line is not None:
            indentation = len(line) - len(line.lstrip())

            if active_nested is not None and indentation >= 8:
                nested_parts[active_nested][1].append(line.strip())
            else:
                entry_parts.append(line.strip())
                active_nested = None

            continue

        if entry_line is not None:
            entry_parts.append(line)
            active_nested = None
            lazy_continuation_lines.append(line_number)

            continue

        invalid_lines.append(line_number)

    finish_entry()

    return entries, invalid_lines, lazy_continuation_lines


def _section_entries(section: _Section, pattern: re.Pattern[str], *, path: str, select: frozenset[str]) -> tuple[list[re.Match[str]], list[Violation]]:
    entries: list[re.Match[str]] = []
    diagnostics: list[Violation] = []
    logical_entries, invalid_lines, lazy_continuation_lines = _logical_entries(section)

    for entry in logical_entries:
        match = pattern.fullmatch(entry.text)

        if match is None:
            if "ETD103" in select:
                diagnostics.append(_diagnostic(path, entry.line, "ETD103", f"invalid {section.name} entry format."))

            continue

        description = match.groupdict().get("description")

        if "ETD103" in select and description is not None and not _ends_with_punctuation(description):
            diagnostics.append(_diagnostic(path, entry.line, "ETD103", f"{section.name} descriptions must end with punctuation."))

        if "ETD103" in select:
            diagnostics.extend(_diagnostic(path, line, "ETD103", f"nested {section.name} bullets must end with punctuation.") for line, text in entry.nested if not _ends_with_punctuation(text))

        entries.append(match)

    if "ETD103" in select:
        diagnostics.extend(_diagnostic(path, line, "ETD103", f"invalid {section.name} entry format.") for line in invalid_lines)
        diagnostics.extend(_diagnostic(path, line, "ETD103", "wrapped bullet continuations must be indented.") for line in lazy_continuation_lines)

    return entries, diagnostics


def _validate_structure(parsed: _ParsedDocstring, node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef, *, path: str, select: frozenset[str]) -> list[Violation]:
    diagnostics: list[Violation] = []
    allowed = _CLASS_SECTIONS if isinstance(node, ast.ClassDef) else _CALLABLE_SECTIONS
    names = tuple(parsed.sections)
    known_names = tuple(name for name in names if name in allowed)

    if "ETD103" in select:
        if not parsed.summary:
            diagnostics.append(_diagnostic(path, parsed.line, "ETD103", "docstrings must begin with an explanatory summary."))
        elif not _ends_with_punctuation(parsed.summary[-1]):
            diagnostics.append(_diagnostic(path, parsed.line, "ETD103", "docstring summaries must end with punctuation."))

        for name in names:
            if name not in allowed:
                diagnostics.append(_diagnostic(path, parsed.sections[name].line, "ETD103", f"unknown or misplaced {name} section."))

        expected_order = tuple(name for name in allowed if name in known_names)

        if known_names != expected_order:
            diagnostics.append(_diagnostic(path, parsed.line, "ETD103", "docstring sections are not in the required order."))

    patterns = {
        "Arguments": _NAMED_ENTRY_PATTERN,
        "Attributes": _NAMED_ENTRY_PATTERN,
        "Members": _MEMBER_ENTRY_PATTERN,
        "Properties": _NAMED_ENTRY_PATTERN,
        "Methods": _METHOD_ENTRY_PATTERN,
        "Returns": _RETURN_ENTRY_PATTERN,
        "Yields": _RETURN_ENTRY_PATTERN,
        "Updates": _UPDATE_ENTRY_PATTERN,
        "Raises": _RAISE_ENTRY_PATTERN,
    }

    for name, pattern in patterns.items():
        section = parsed.sections.get(name)

        if section is not None:
            _, entry_diagnostics = _section_entries(section, pattern, path=path, select=select)
            diagnostics.extend(entry_diagnostics)

    example = parsed.sections.get("Example")

    if example is not None and "ETD103" in select:
        nonempty = [line.strip() for _, line in example.content if line.strip()]

        if len(nonempty) < 2 or nonempty[0] != "```python" or nonempty[-1] != "```":
            diagnostics.append(_diagnostic(path, example.line, "ETD103", "Example sections must contain a fenced Python code block."))

    return diagnostics


def _parameter_names(node: ast.FunctionDef | ast.AsyncFunctionDef, *, method: bool) -> tuple[str, ...]:
    positional = [*node.args.posonlyargs, *node.args.args]

    if method and positional and positional[0].arg in {"self", "cls"}:
        positional = positional[1:]

    names = [argument.arg for argument in positional]

    if node.args.vararg is not None:
        names.append(f"*{node.args.vararg.arg}")

    names.extend(argument.arg for argument in node.args.kwonlyargs)

    if node.args.kwarg is not None:
        names.append(f"**{node.args.kwarg.arg}")

    return tuple(names)


def _parameter_types(node: ast.FunctionDef | ast.AsyncFunctionDef, *, method: bool) -> dict[str, str]:
    positional = [*node.args.posonlyargs, *node.args.args]
    positional_defaults: list[ast.expr | None] = [None] * (len(positional) - len(node.args.defaults)) + list(node.args.defaults)
    parameters: list[tuple[str, ast.arg, ast.expr | None]] = [(argument.arg, argument, default) for argument, default in zip(positional, positional_defaults, strict=True)]

    if method and parameters and parameters[0][0] in {"self", "cls"}:
        parameters = parameters[1:]

    if node.args.vararg is not None:
        parameters.append((f"*{node.args.vararg.arg}", node.args.vararg, None))

    parameters.extend((argument.arg, argument, default) for argument, default in zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True))

    if node.args.kwarg is not None:
        parameters.append((f"**{node.args.kwarg.arg}", node.args.kwarg, None))

    expected: dict[str, str] = {}

    for name, argument, default in parameters:
        if argument.annotation is None:
            continue

        documented_type = ast.unparse(argument.annotation)

        if default is not None:
            documented_type += f" = {ast.unparse(default)}"

        expected[name] = documented_type

    return expected


def _types_match(documented: str, expected: str) -> bool:
    if documented == expected:
        return True

    documented_annotation, documented_separator, documented_default = documented.partition(" = ")
    expected_annotation, expected_separator, expected_default = expected.partition(" = ")

    if documented_annotation != expected_annotation or documented_separator != expected_separator:
        return False

    try:
        return ast.literal_eval(documented_default) == ast.literal_eval(expected_default)
    except (SyntaxError, ValueError):
        return False


def _annotation_returns_value(annotation: ast.expr | None) -> bool:
    if annotation is None or (isinstance(annotation, ast.Constant) and annotation.value is None):
        return False

    name = annotation.id if isinstance(annotation, ast.Name) else annotation.attr if isinstance(annotation, ast.Attribute) else ""

    return name not in {"None", "NoReturn", "Never"}


def _iter_body_nodes(statements: list[ast.stmt]) -> list[ast.AST]:
    nodes: list[ast.AST] = []
    pending: list[ast.AST] = list(reversed(statements))

    while pending:
        node = pending.pop()

        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
            continue

        nodes.append(node)

        for child in reversed(list(ast.iter_child_nodes(node))):
            pending.append(child)

    return nodes


def _attribute_target(target: ast.expr) -> str | None:
    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id in {"self", "cls"}:
        return f"{target.value.id}.{target.attr}"

    if isinstance(target, ast.Subscript):
        return _attribute_target(target.value)

    return None


def _raise_name(node: ast.Raise) -> str | None:
    exception = node.exc

    if isinstance(exception, ast.Call):
        exception = exception.func

    if isinstance(exception, ast.Name):
        return exception.id

    if isinstance(exception, ast.Attribute):
        return exception.attr

    return None


def _body_facts(node: ast.FunctionDef | ast.AsyncFunctionDef) -> _BodyFacts:
    returns_value = False
    yields_value = False
    raised: set[str] = set()
    has_unknown_raise = False
    mutations: dict[str, None] = {}
    helper_calls: dict[str, None] = {}

    for child in _iter_body_nodes(node.body):
        if isinstance(child, ast.Return) and child.value is not None:
            returns_value = True
        elif isinstance(child, ast.Yield | ast.YieldFrom):
            yields_value = True
        elif isinstance(child, ast.Raise):
            name = _raise_name(child)

            if name is None:
                has_unknown_raise = True
            else:
                raised.add(name)
        elif isinstance(child, ast.Assign):
            for target in child.targets:
                mutation = _attribute_target(target)

                if mutation is not None:
                    mutations.setdefault(mutation, None)
        elif isinstance(child, ast.AnnAssign | ast.AugAssign):
            target = _attribute_target(child.target)

            if target is not None:
                mutations.setdefault(target, None)
        elif isinstance(child, ast.Delete):
            for target in child.targets:
                mutation = _attribute_target(target)

                if mutation is not None:
                    mutations.setdefault(mutation, None)
        elif isinstance(child, ast.Call):
            function = child.func

            if isinstance(function, ast.Name) and function.id == "setattr" and len(child.args) >= 2 and isinstance(child.args[0], ast.Name) and child.args[0].id in {"self", "cls"} and isinstance(child.args[1], ast.Constant) and isinstance(child.args[1].value, str):
                mutations.setdefault(f"{child.args[0].id}.{child.args[1].value}", None)
            elif isinstance(function, ast.Attribute) and isinstance(function.value, ast.Name) and function.value.id in {"self", "cls"}:
                helper_calls.setdefault(function.attr, None)
            elif isinstance(function, ast.Attribute) and function.attr in _MUTATOR_NAMES:
                target = _attribute_target(function.value)

                if target is not None:
                    mutations.setdefault(target, None)

    return _BodyFacts(returns_value, yields_value, frozenset(raised), has_unknown_raise, tuple(mutations), tuple(helper_calls))


def _section_names(parsed: _ParsedDocstring, section_name: str, pattern: re.Pattern[str]) -> tuple[str, ...]:
    section = parsed.sections.get(section_name)

    if section is None:
        return ()

    entries, _ = _section_entries(section, pattern, path="", select=frozenset())
    names = [entry.group("name") for entry in entries if "name" in entry.groupdict()]

    return tuple(names)


def _validate_callable(parsed: _ParsedDocstring, node: ast.FunctionDef | ast.AsyncFunctionDef, *, path: str, select: frozenset[str], method: bool, short: bool, mutations: tuple[str, ...] | None = None) -> list[Violation]:
    diagnostics: list[Violation] = []
    parameters = _parameter_names(node, method=method)
    documented_parameters = _section_names(parsed, "Arguments", _NAMED_ENTRY_PATTERN)

    if "ETD104" in select:
        if parameters and "Arguments" not in parsed.sections:
            if not short:
                diagnostics.append(_diagnostic(path, node.lineno, "ETD104", "public callables with arguments must include an Arguments section."))
        elif documented_parameters != parameters:
            line = parsed.sections["Arguments"].line
            diagnostics.append(_diagnostic(path, line, "ETD104", f"documented arguments {documented_parameters!r} do not match signature arguments {parameters!r}."))
        elif not parameters and "Arguments" in parsed.sections:
            diagnostics.append(_diagnostic(path, parsed.sections["Arguments"].line, "ETD104", "callables without arguments must not include an Arguments section."))
        elif parameters:
            entries, _ = _section_entries(parsed.sections["Arguments"], _NAMED_ENTRY_PATTERN, path=path, select=frozenset())
            documented_types = {entry.group("name"): entry.group("type") for entry in entries}
            mismatches = {name: (documented_types[name], expected) for name, expected in _parameter_types(node, method=method).items() if not _types_match(documented_types[name], expected)}

            if mismatches:
                details = ", ".join(f"{name}: {documented!r} != {expected!r}" for name, (documented, expected) in mismatches.items())
                diagnostics.append(_diagnostic(path, parsed.sections["Arguments"].line, "ETD104", f"documented argument types or defaults may not match the signature ({details}).", severity=Severity.WARNING))

    facts = _body_facts(node)
    needs_yields = facts.yields_value
    needs_returns = not needs_yields and (facts.returns_value or _annotation_returns_value(node.returns))
    has_returns = "Returns" in parsed.sections
    has_yields = "Yields" in parsed.sections

    if "ETD105" in select:
        if needs_yields and not has_yields and not short:
            diagnostics.append(_diagnostic(path, node.lineno, "ETD105", "generators must include a Yields section."))
        elif needs_returns and not has_returns and not short:
            diagnostics.append(_diagnostic(path, node.lineno, "ETD105", "value-returning callables must include a Returns section."))
        elif has_returns and has_yields:
            diagnostics.append(_diagnostic(path, node.lineno, "ETD105", "a callable cannot document both Returns and Yields sections."))
        elif has_returns and not needs_returns:
            diagnostics.append(_diagnostic(path, parsed.sections["Returns"].line, "ETD105", "the Returns section may be unnecessary for a callable which returns no value.", severity=Severity.WARNING))

    documented_raises = set(_section_names(parsed, "Raises", _RAISE_ENTRY_PATTERN))

    if "ETD106" in select and (facts.raised or facts.has_unknown_raise):
        if "Raises" not in parsed.sections:
            if not short:
                diagnostics.append(_diagnostic(path, node.lineno, "ETD106", "a callable with explicit raise statements should include a Raises section.", severity=Severity.WARNING))
        else:
            missing = facts.raised - documented_raises

            if missing:
                diagnostics.append(_diagnostic(path, parsed.sections["Raises"].line, "ETD106", f"Raises section does not mention explicitly raised exceptions: {', '.join(sorted(missing))}.", severity=Severity.WARNING))

    effective_mutations = facts.mutations if mutations is None else mutations

    if "ETD107" in select and method and not short and effective_mutations and "Updates" not in parsed.sections:
        diagnostics.append(_diagnostic(path, node.lineno, "ETD107", f"a state-mutating method should include an Updates section ({', '.join(effective_mutations)}).", severity=Severity.WARNING))

    return diagnostics


def _is_property(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any((isinstance(decorator, ast.Name) and decorator.id == "property") or (isinstance(decorator, ast.Attribute) and decorator.attr in {"setter", "deleter"}) for decorator in node.decorator_list)


def _checked_methods(node: ast.ClassDef, *, skip_private_functions: bool) -> tuple[ast.FunctionDef | ast.AsyncFunctionDef, ...]:
    return tuple(statement for statement in node.body if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef) and statement.name != "__init__" and (not skip_private_functions or not _is_private_name(statement.name)) and not _is_property(statement))


def _public_methods(node: ast.ClassDef, *, skip_private_functions: bool) -> tuple[ast.FunctionDef | ast.AsyncFunctionDef, ...]:
    return tuple(statement for statement in _checked_methods(node, skip_private_functions=skip_private_functions) if not _is_dunder(statement.name))


def _public_properties(node: ast.ClassDef, *, skip_private_functions: bool) -> tuple[ast.FunctionDef | ast.AsyncFunctionDef, ...]:
    return tuple(statement for statement in node.body if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef) and (not skip_private_functions or not _is_private_name(statement.name)) and any(isinstance(decorator, ast.Name) and decorator.id == "property" for decorator in statement.decorator_list))


def _deduplicate_names(nodes: tuple[ast.FunctionDef | ast.AsyncFunctionDef, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(node.name for node in nodes))


def _inventories_match(documented: tuple[str, ...], expected: tuple[str, ...]) -> bool:
    return len(documented) == len(expected) and set(documented) == set(expected)


def _is_typed_dict(node: ast.ClassDef) -> bool:
    return any((isinstance(base, ast.Name) and base.id == "TypedDict") or (isinstance(base, ast.Attribute) and base.attr == "TypedDict") for base in node.bases)


def _is_enum(node: ast.ClassDef) -> bool:
    enum_bases = {"Enum", "Flag", "IntEnum", "IntFlag", "ReprEnum", "StrEnum"}

    return any((isinstance(base, ast.Name) and base.id in enum_bases) or (isinstance(base, ast.Attribute) and base.attr in enum_bases) for base in node.bases)


def _enum_members(node: ast.ClassDef) -> tuple[str, ...]:
    members: list[str] = []

    for statement in node.body:
        if isinstance(statement, ast.Assign):
            members.extend(target.id for target in statement.targets if isinstance(target, ast.Name) and not target.id.startswith("_"))
        elif isinstance(statement, ast.AnnAssign) and statement.value is not None and isinstance(statement.target, ast.Name) and not statement.target.id.startswith("_"):
            members.append(statement.target.id)

    return tuple(dict.fromkeys(members))


def _class_attributes(node: ast.ClassDef) -> tuple[tuple[str, ...], tuple[str, ...]]:
    declared: list[str] = []
    inferred: list[str] = []

    for statement in node.body:
        if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name) and not statement.target.id.startswith("_"):
            annotation = ast.unparse(statement.annotation)

            if not annotation.startswith("ClassVar") and ".ClassVar" not in annotation:
                declared.append(statement.target.id)

        if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef) and statement.name == "__init__":
            for mutation in _body_facts(statement).mutations:
                _, _, name = mutation.partition(".")

                if name and not name.startswith("_"):
                    inferred.append(name)

    return tuple(dict.fromkeys(declared)), tuple(dict.fromkeys(inferred))


def _mutation_summaries(node: ast.ClassDef) -> dict[str, tuple[str, ...]]:
    methods = {statement.name: statement for statement in node.body if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef)}
    facts = {name: _body_facts(method) for name, method in methods.items()}
    summaries = {name: dict.fromkeys(method_facts.mutations) for name, method_facts in facts.items()}
    changed = True

    while changed:
        changed = False

        for name, method_facts in facts.items():
            combined = summaries[name].copy()

            for called in method_facts.helper_calls:
                if called in summaries:
                    combined.update(summaries[called])

            if combined != summaries[name]:
                summaries[name] = combined
                changed = True

    return {name: tuple(mutations) for name, mutations in summaries.items()}


def _validate_class(source: str, parsed: _ParsedDocstring, node: ast.ClassDef, *, path: str, select: frozenset[str], short_function_lines: int, skip_private_functions: bool) -> list[Violation]:
    diagnostics: list[Violation] = []
    methods = _public_methods(node, skip_private_functions=skip_private_functions)
    properties = _public_properties(node, skip_private_functions=skip_private_functions)
    expected_methods = _deduplicate_names(methods)
    expected_properties = _deduplicate_names(properties)
    documented_methods = _section_names(parsed, "Methods", _METHOD_ENTRY_PATTERN)
    documented_properties = _section_names(parsed, "Properties", _NAMED_ENTRY_PATTERN)

    if "ETD108" in select:
        if not _inventories_match(documented_methods, expected_methods):
            diagnostics.append(_diagnostic(path, node.lineno, "ETD108", f"documented methods {documented_methods!r} do not match public methods {expected_methods!r}."))

        if not _inventories_match(documented_properties, expected_properties):
            diagnostics.append(_diagnostic(path, node.lineno, "ETD108", f"documented properties {documented_properties!r} do not match public properties {expected_properties!r}."))

    documented_members = _section_names(parsed, "Members", _MEMBER_ENTRY_PATTERN)

    if "ETD110" in select:
        if not _is_enum(node) and "Members" in parsed.sections:
            diagnostics.append(_diagnostic(path, parsed.sections["Members"].line, "ETD110", "Members sections are only valid for enum classes."))
        elif _is_enum(node):
            expected_members = _enum_members(node)

            if not _inventories_match(documented_members, expected_members):
                diagnostics.append(_diagnostic(path, node.lineno, "ETD110", f"documented members {documented_members!r} do not match public enum members {expected_members!r}."))

    declared_attributes, inferred_attributes = _class_attributes(node)
    expected_attributes = tuple(dict.fromkeys((*declared_attributes, *inferred_attributes)))
    documented_attributes = _section_names(parsed, "Attributes", _NAMED_ENTRY_PATTERN)

    if "ETD109" in select and not _is_typed_dict(node) and documented_attributes != expected_attributes:
        severity = Severity.ERROR if declared_attributes else Severity.WARNING
        diagnostics.append(_diagnostic(path, node.lineno, "ETD109", f"documented attributes {documented_attributes!r} do not match detected public attributes {expected_attributes!r}.", severity=severity))

    initializer = next((statement for statement in node.body if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef) and statement.name == "__init__"), None)
    initializer_is_short = initializer is not None and short_function_lines > 0 and _function_implementation_lines(source, initializer) <= short_function_lines

    if initializer is not None and "ETD106" in select:
        facts = _body_facts(initializer)
        documented_raises = set(_section_names(parsed, "Raises", _RAISE_ENTRY_PATTERN))

        if (facts.raised or facts.has_unknown_raise) and "Raises" not in parsed.sections:
            if not initializer_is_short:
                diagnostics.append(_diagnostic(path, initializer.lineno, "ETD106", "a class initializer with explicit raise statements should be documented in the class Raises section.", severity=Severity.WARNING))
        else:
            missing = facts.raised - documented_raises

            if missing:
                diagnostics.append(_diagnostic(path, parsed.sections["Raises"].line, "ETD106", f"class Raises section does not mention initializer exceptions: {', '.join(sorted(missing))}.", severity=Severity.WARNING))

    return diagnostics


def _analyze_callable(source: str, node: ast.FunctionDef | ast.AsyncFunctionDef, *, path: str, select: frozenset[str], method: bool, short_function_lines: int, mutations: tuple[str, ...] | None = None, property_method: bool = False) -> list[Violation]:
    parsed, diagnostics = _parse_docstring(source, node, path=path, select=select)

    if parsed is None:
        if "ETD101" in select:
            diagnostics.append(_diagnostic(path, node.lineno, "ETD101", f"public callable {node.name!r} has no docstring.", severity=Severity.WARNING))

        return diagnostics

    diagnostics.extend(_validate_structure(parsed, node, path=path, select=select))

    if not property_method:
        short = short_function_lines > 0 and _function_implementation_lines(source, node) <= short_function_lines
        diagnostics.extend(_validate_callable(parsed, node, path=path, select=select, method=method, short=short, mutations=mutations))

    return diagnostics


def _analyze_class(source: str, node: ast.ClassDef, *, path: str, select: frozenset[str], short_function_lines: int, skip_private_functions: bool) -> list[Violation]:
    parsed, diagnostics = _parse_docstring(source, node, path=path, select=select)

    if parsed is None:
        if "ETD101" in select:
            diagnostics.append(_diagnostic(path, node.lineno, "ETD101", f"public class {node.name!r} has no docstring.", severity=Severity.WARNING))
    else:
        diagnostics.extend(_validate_structure(parsed, node, path=path, select=select))
        diagnostics.extend(_validate_class(source, parsed, node, path=path, select=select, short_function_lines=short_function_lines, skip_private_functions=skip_private_functions))

    mutation_summaries = _mutation_summaries(node)

    for method in _checked_methods(node, skip_private_functions=skip_private_functions):
        diagnostics.extend(_analyze_callable(source, method, path=path, select=select, method=True, short_function_lines=short_function_lines, mutations=mutation_summaries.get(method.name)))

    for property_node in _public_properties(node, skip_private_functions=skip_private_functions):
        diagnostics.extend(_analyze_callable(source, property_node, path=path, select=select, method=True, short_function_lines=short_function_lines, property_method=True))

    return diagnostics


def check_docstrings(source: str, tree: ast.Module, *, path: str, select: frozenset[str], short_function_lines: int, skip_private_files: bool, skip_private_functions: bool, skip_private_classes: bool) -> list[Violation]:
    """---
    Check public docstrings against the selected documentation rules.

    #### Arguments
    - source: `str` — The Python source being checked.
    - tree: `ast.Module` — The parsed syntax tree for the source.
    - path: `str` — The displayed source path.
    - select: `frozenset[str]` — The selected rule codes.
    - short_function_lines: `int` — The maximum implementation lines which may omit multiline documentation sections.
    - skip_private_files: `bool` — Whether to skip docstring checks in single-underscore-prefixed files.
    - skip_private_functions: `bool` — Whether to skip docstring checks for single-underscore-prefixed functions and methods.
    - skip_private_classes: `bool` — Whether to skip docstring checks for single-underscore-prefixed classes.

    #### Returns
    - `list[Violation]` — The detected documentation diagnostics.
    """

    diagnostics: list[Violation] = []

    if skip_private_files and _is_private_file(path):
        return diagnostics

    for statement in tree.body:
        if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef) and (not skip_private_functions or not _is_private_name(statement.name)):
            diagnostics.extend(_analyze_callable(source, statement, path=path, select=select, method=False, short_function_lines=short_function_lines))
        elif isinstance(statement, ast.ClassDef) and (not skip_private_classes or not _is_private_name(statement.name)):
            diagnostics.extend(_analyze_class(source, statement, path=path, select=select, short_function_lines=short_function_lines, skip_private_functions=skip_private_functions))

    return sorted(diagnostics, key=lambda diagnostic: (diagnostic.line, diagnostic.code, diagnostic.message))
