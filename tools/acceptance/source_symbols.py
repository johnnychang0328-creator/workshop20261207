"""Python and JavaScript symbol extraction for the acceptance builder (task 2.7 split).

Moved unchanged from build_pdfs.py so that the builder stays under 700 lines. `python_symbol_range`
and `js_symbol_range` return 1-based (first, last) line numbers. The sources are read as text and
never executed.
"""

from __future__ import annotations

import ast
import re


class BuildError(Exception):
    """A content, data or path problem. `line` is the 1-based line of the fragment, when known."""

    def __init__(self, message: str, line: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.line = line


# ---------- Python symbols ----------

_PY_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def python_symbol_range(text: str, name: str) -> tuple[int, int]:
    """Return (first, last) 1-based lines of a top-level def/class or `Class.method`, with decorators."""
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        raise BuildError(f"cannot parse Python source: {exc.msg} (line {exc.lineno})", exc.lineno) from exc
    found: list[ast.AST] = []
    for node in tree.body:
        if not isinstance(node, _PY_DEFS):
            continue
        if node.name == name:
            found.append(node)
        if isinstance(node, ast.ClassDef):
            found.extend(
                child
                for child in node.body
                if isinstance(child, _PY_DEFS[:2]) and f"{node.name}.{child.name}" == name
            )
    if not found:
        raise BuildError(f"symbol {name!r} not found at module level")
    if len(found) > 1:
        raise BuildError(f"symbol {name!r} is ambiguous ({len(found)} matches)")
    node = found[0]
    first = min([node.lineno, *(d.lineno for d in node.decorator_list)])
    return first, node.end_lineno


# ---------- JavaScript symbols ----------

_JS_CLOSE_TO_OPEN = {")": "(", "]": "[", "}": "{"}
_REGEX_AFTER_CHARS = frozenset("(,=:[!&|?{};~+-*%<>^}")
_REGEX_AFTER_WORDS = frozenset(
    {"return", "typeof", "case", "do", "else", "in", "of", "void", "delete",
     "throw", "yield", "await", "instanceof", "new"}
)
_JS_WORD = re.compile(r"[A-Za-z_$\u0080-\uffff][\w$\u0080-\uffff]*")
_JS_NUMBER = re.compile(r"\d[\w.]*")


def _js_string_end(text: str, i: int) -> int:
    quote = text[i]
    j = i + 1
    while j < len(text):
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == "\n":
            break
        if c == quote:
            return j + 1
        j += 1
    raise BuildError("unterminated string literal in JavaScript source")


def _js_regex_end(text: str, i: int) -> int:
    j, in_class = i + 1, False
    while j < len(text):
        c = text[j]
        if c == "\n":
            break
        if c == "\\":
            j += 2
            continue
        if in_class:
            in_class = c != "]"
        elif c == "[":
            in_class = True
        elif c == "/":
            j += 1
            while j < len(text) and text[j].isalpha():
                j += 1
            return j
        j += 1
    raise BuildError("unterminated regular expression literal in JavaScript source")


def _ends_value(token: str) -> bool:
    return bool(token) and (token[-1].isalnum() or token[-1] in "_$)]}'\"`")


def _js_events(text: str, pos: int):
    """Yield (kind, value, index) code tokens from `pos`: open, close, semi, nl, arrow, sig."""
    stack: list[str] = []
    prev = ""
    i, n = pos, len(text)
    while i < n:
        ch = text[i]
        if stack and stack[-1] == "`":
            if ch == "\\":
                i += 2
            elif ch == "`":
                stack.pop()
                prev = "`"
                i += 1
            elif text.startswith("${", i):
                stack.append("${")
                yield ("open", "${", i)
                prev = "{"
                i += 2
            else:
                i += 1
            continue
        if ch == "\n":
            yield ("nl", ch, i)
            i += 1
            continue
        if ch in " \t\r\f\v":
            i += 1
            continue
        if text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end < 0 else end
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            if end < 0:
                raise BuildError("unterminated block comment in JavaScript source")
            i = end + 2
            continue
        if ch in "'\"":
            end = _js_string_end(text, i)
            yield ("sig", text[i:end], i)
            prev = text[i:end]
            i = end
            continue
        if ch == "`":
            stack.append("`")
            yield ("sig", "`", i)
            prev = "`"
            i += 1
            continue
        if ch == "/" and (not prev or prev in _REGEX_AFTER_WORDS or prev[-1] in _REGEX_AFTER_CHARS):
            end = _js_regex_end(text, i)
            yield ("sig", text[i:end], i)
            prev = text[i:end]
            i = end
            continue
        if ch in "([{":
            stack.append(ch)
            yield ("open", ch, i)
            prev = ch
            i += 1
            continue
        if ch in ")]}":
            if stack and stack[-1] == "${" and ch == "}":
                stack.pop()
            elif stack and stack[-1] in ("(", "[", "{") and stack[-1] == _JS_CLOSE_TO_OPEN[ch]:
                stack.pop()
            else:
                raise BuildError(f"unbalanced {ch!r} in JavaScript source")
            yield ("close", ch, i)
            prev = ch
            i += 1
            continue
        if ch == ";":
            yield ("semi", ch, i)
            prev = ch
            i += 1
            continue
        if text.startswith("=>", i):
            yield ("arrow", "=>", i)
            prev = "=>"
            i += 2
            continue
        word = _JS_WORD.match(text, i) or _JS_NUMBER.match(text, i)
        if word:
            yield ("sig", word.group(), i)
            prev = word.group()
            i = word.end()
            continue
        yield ("sig", ch, i)
        prev = ch
        i += 1
    if stack:
        raise BuildError("unterminated bracket or template literal in JavaScript source")


def _js_definition_end(text: str, start: int) -> int:
    """Return the index of the last character of the function or arrow that starts at `start`."""
    depth, state, last = 0, "header", ""
    for kind, value, index in _js_events(text, start):
        if kind == "open":
            depth += 1
        elif kind == "close":
            depth -= 1
        if state == "header":
            if kind == "open" and value != "(":
                raise BuildError("expected a parameter list after the function name")
            if kind == "close" and depth == 0:
                state = "after"
            continue
        if state == "after":
            if kind == "arrow":
                state = "arrow"
            elif kind == "open" and value == "{":
                state = "body"
            elif kind in ("sig", "semi", "open"):
                raise BuildError("cannot find the body of the definition")
            continue
        if state == "arrow":
            if kind == "open" and value == "{":
                state = "body"
                continue
            if kind == "nl":
                continue
            if kind in ("close", "semi"):
                raise BuildError("cannot find the body of the arrow function")
            state = "expr"
        if state == "body":
            if kind == "close" and depth == 0:
                return index
            continue
        if kind == "semi" and depth == 0:
            return index
        if kind == "nl" and depth == 0 and _ends_value(last):
            return index
        if kind in ("sig", "open", "close"):
            last = value
    raise BuildError("unterminated definition in JavaScript source")


def js_symbol_range(text: str, name: str) -> tuple[int, int]:
    """Return (first, last) 1-based lines of a JS function or const arrow/function by brace matching."""
    esc_name = re.escape(name)
    pattern = re.compile(
        rf"(?m)^[ \t]*(?:export[ \t]+)?(?:async[ \t]+)?function[ \t]+{esc_name}[ \t]*\("
        rf"|^[ \t]*(?:const|let|var)[ \t]+{esc_name}[ \t]*=[ \t]*(?:async[ \t]+)?(?:function\b|\()"
    )
    matches = list(pattern.finditer(text))
    if not matches:
        raise BuildError(f"symbol {name!r} not found (looked for 'function {name}(' and 'const {name} =')")
    if len(matches) > 1:
        raise BuildError(f"symbol {name!r} is ambiguous ({len(matches)} matches)")
    start = matches[0].start()
    end = _js_definition_end(text, start)
    return text.count("\n", 0, start) + 1, text.count("\n", 0, end) + 1

