"""Translate between local Markdown (CommonMark + GFM) and Notion-flavored Markdown.

Notion stores pages as blocks and serializes them on every read, so its output
is not the text that was written. The v2 format keeps block structure (pipe
tables, blank lines between blocks, space-indented lists) but writes inline
formatting as HTML-like tags, escapes most punctuation, splits formatting at
every rich-text run boundary, and abbreviates code languages. ``from_notion``
rewrites that output into conventional Markdown, so a note pushed in this
canonical style reads back unchanged. Anything not recognized passes through
verbatim, so unsupported Notion constructs survive a later push.
"""
import re

# Notion stores the language named by a fence, then emits its own short alias.
# Map the aliases back to common names; "plain text" is the unlabeled fence.
_LANGUAGES = {"py": "python", "ts": "typescript", "rs": "rust", "c++": "cpp", "txt": ""}

_FENCE = re.compile(r"^( *)(`{3,}|~{3,})(.*)$")
_TABLE_DELIMITER = re.compile(r"^ *\|(?: *:?-+:? *\|)+ *$")
_THEMATIC_BREAK = re.compile(r"^ *([-*_])(?: *\1){2,} *$")
_HEADING = re.compile(r"^(#{1,6} +)(.*)$")
_QUOTE = re.compile(r"^((?: *> ?)+)(.*)$")
_LIST_ITEM = re.compile(r"^( *)([-*+]|\d{1,9}[.)])( +)(\[[ xX]\] +)?(.*)$")
_INDENTED = re.compile(r"^( +)(.*)$")
_FORMAT_TAG = re.compile(r"<(/?)([bis])>")
_BREAK_TAG = re.compile(r"<br\s*/?>")
_CODE_TAG = re.compile(r"<code>(.*?)</code>", re.DOTALL)
_OTHER_TAG = re.compile(r"</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>]*)?/?>")
_HTML_LIKE = re.compile(r"<[A-Za-z/!?][^<>\n]*>")
_ENTITY = re.compile(r"&(?:#[0-9]+|#[xX][0-9A-Fa-f]+|[A-Za-z][A-Za-z0-9]*);")
_ORDERED_START = re.compile(r"^(\d{1,9})([.)])(?= |$)")
_PUNCTUATION = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")
_DELIMITERS = {"b": "**", "i": "*", "s": "~~"}


def to_notion(markdown: str) -> str:
    """Prepare local Markdown for Notion's v2 parser.

    Notion stores an unlabeled code fence as JavaScript; label it as plain text.
    """
    lines, fence = [], None
    for line in markdown.split("\n"):
        match = _FENCE.match(line)
        if fence is None and match:
            fence = match[2]
            if not match[3].strip() and match[2][0] == "`":
                line = f"{match[1]}{match[2]}text"
        elif fence is not None and match and match[2][0] == fence[0] and len(match[2]) >= len(fence) and not match[3].strip():
            fence = None
        lines.append(line)
    return "\n".join(lines)


def from_notion(markdown: str) -> str:
    """Rewrite Notion v2 output as conventional Markdown with a final newline."""
    output, fence = [], None
    for line in markdown.split("\n"):
        match = _FENCE.match(line)
        if fence is not None:
            output.append(line)
            if match and match[2][0] == fence[0] and len(match[2]) >= len(fence) and not match[3].strip():
                fence = None
            continue
        if match:
            fence = match[2]
            language = match[3].strip()
            output.append(f"{match[1]}{match[2]}{_LANGUAGES.get(language, language)}")
            continue
        # Notion wraps a list item's child paragraphs in <p> where blank lines were.
        if line.strip() in {"", "<p>", "</p>"}:
            if output and output[-1] != "":
                output.append("")
            continue
        output.append(_block(line))
    text = "\n".join(output).strip("\n")
    return text + "\n" if text else ""


def _block(line):
    if _TABLE_DELIMITER.match(line) or _THEMATIC_BREAK.match(line):
        return line
    if line.lstrip().startswith("|"):
        return _table_row(line)
    if match := _HEADING.match(line):
        return match[1] + _inline(match[2], indent="", block_start=True)
    if match := _QUOTE.match(line):
        return match[1] + _inline(match[2], indent=match[1], block_start=True)
    if match := _LIST_ITEM.match(line):
        prefix = match[1] + match[2] + match[3] + (match[4] or "")
        return prefix + _inline(match[5], indent=" " * len(match[1] + match[2] + match[3]), block_start=True)
    if match := _INDENTED.match(line):
        return match[1] + _inline(match[2], indent=match[1], block_start=True)
    return _inline(line, indent="", block_start=True)


def _table_row(line):
    indent = line[:len(line) - len(line.lstrip())]
    cells, current, index, body = [], "", 0, line.strip()
    if body.startswith("|"):
        body = body[1:]
    while index < len(body):
        code = _CODE_TAG.match(body, index)
        if code:
            current += code[0]
            index = code.end()
        elif body.startswith("\\|", index):
            current += "\\|"
            index += 2
        elif body[index] == "\\" and index + 1 < len(body):
            current += body[index:index + 2]
            index += 2
        elif body[index] == "|":
            cells.append(current)
            current = ""
            index += 1
        else:
            current += body[index]
            index += 1
    if current.strip():
        cells.append(current)
    return indent + "| " + " | ".join(_inline(cell.strip(), indent="", table=True) for cell in cells) + " |"


# Inline content becomes a sequence of items: ("text", char, marks, link),
# ("code", content, marks, link), ("break", None, marks, link), ("raw", text, None, None).

def _parse(text):
    items, marks, link_stack = [], [], []
    index = 0

    def add(kind, value):
        items.append((kind, value, frozenset(marks), link_stack[-1] if link_stack else None))

    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text) and text[index + 1] in _PUNCTUATION:
            add("text", text[index + 1])
            index += 2
            continue
        if char == "<":
            if match := _CODE_TAG.match(text, index):
                add("code", match[1])
                index = match.end()
                continue
            if match := _BREAK_TAG.match(text, index):
                add("break", None)
                index = match.end()
                continue
            if match := _FORMAT_TAG.match(text, index):
                if match[1]:
                    if match[2] in marks:
                        marks.remove(match[2])
                else:
                    marks.append(match[2])
                index = match.end()
                continue
            if match := _OTHER_TAG.match(text, index):
                items.append(("raw", match[0], None, None))
                index = match.end()
                continue
        if char == "[" and (end := _link_end(text, index)):
            label_end, url_end = end
            link_stack.append(text[label_end + 2:url_end])
            items.extend(_parse_nested(text[index + 1:label_end], marks, link_stack))
            link_stack.pop()
            index = url_end + 1
            continue
        if char in "$`*_~":
            # Unescaped syntax Notion did not translate to tags (for example, math):
            # keep it verbatim rather than reinterpret it.
            items.append(("raw", char, None, None))
            index += 1
            continue
        add("text", char)
        index += 1
    return items


def _parse_nested(text, marks, link_stack):
    outer = list(marks)
    nested = _parse(text)
    return [(kind, value, frozenset(outer) | item_marks if item_marks is not None else None,
             link_stack[-1] if item_marks is not None else None)
            for kind, value, item_marks, _ in nested]


def _link_end(text, start):
    """Return (index of the label's closing bracket, index of the URL's closing paren)."""
    depth, index = 0, start
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == "<" and (match := _CODE_TAG.match(text, index)):
            index = match.end()
            continue
        if char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                if not text.startswith("(", index + 1):
                    return None
                close = text.find(")", index + 2)
                if close == -1 or any(c.isspace() for c in text[index + 2:close]):
                    return None
                return index, close
        index += 1
    return None


def _trim(items):
    """Move whitespace at the edges of a formatted span outside its delimiters."""
    items = list(items)
    for mark in _DELIMITERS:
        index = 0
        while index < len(items):
            if items[index][2] is None or mark not in items[index][2]:
                index += 1
                continue
            end = index
            while end < len(items) and items[end][2] is not None and mark in items[end][2]:
                end += 1
            spaces = lambda item: item[0] == "break" or (item[0] == "text" and item[1].isspace())
            left, right = index, end
            while left < right and spaces(items[left]):
                left += 1
            while right > left and spaces(items[right - 1]):
                right -= 1
            for position in [*range(index, left), *range(right, end)]:
                kind, value, marks, link = items[position]
                items[position] = (kind, value, marks - {mark}, link)
            index = end
    return items


def _inline(text, *, indent, block_start=False, table=False):
    items = _trim(_parse(text))
    literal = [value for kind, value, _, _ in items if kind == "text"]
    escape_dollar = literal.count("$") >= 2
    escape_tilde = literal.count("~") >= 2
    output, stack, link = [], [], None
    line_start = block_start
    ordered_delimiter = None

    def close_all():
        nonlocal link
        while stack:
            output.append(_DELIMITERS[stack.pop()])
        if link is not None:
            output.append(f"]({link})")
            link = None

    for position, (kind, value, marks, item_link) in enumerate(items):
        if kind == "raw":
            close_all()
            output.append(value)
            line_start = False
            continue
        if item_link != link:
            close_all()
            if item_link is not None:
                output.append("[")
                link = item_link
        wanted = {mark for mark in marks if mark in _DELIMITERS}
        while any(mark not in wanted for mark in stack):
            output.append(_DELIMITERS[stack.pop()])
        opening = sorted(wanted - set(stack), key=lambda mark: -_span_end(items, position, mark, link))
        for mark in opening:
            output.append(_DELIMITERS[mark])
            stack.append(mark)
        if kind == "break":
            output.append("\n" + indent)
            line_start = True
        elif kind == "code":
            output.append(_code_span(value.replace("|", "\\|") if table and "\\|" not in value else value))
            line_start = False
        else:
            following = items[position + 1][1] if position + 1 < len(items) and items[position + 1][0] == "text" else ""
            previous = items[position - 1][1] if position and items[position - 1][0] == "text" else ""
            rest = "".join(v for k, v, _, _ in items[position:position + 200] if k == "text")
            if line_start and (match := _ORDERED_START.match(rest)):
                # "1. Not a list" as text: escape the delimiter after the number.
                ordered_delimiter = position + len(match[1])
            if position == ordered_delimiter:
                output.append("\\" + value)
            else:
                output.append(_escape(value, previous, following, rest, line_start=line_start, table=table,
                                      in_link=link is not None, dollar=escape_dollar, tilde=escape_tilde))
            line_start = False
    close_all()
    return "".join(output)


def _span_end(items, start, mark, link):
    index = start
    while (index < len(items) and items[index][0] != "raw" and items[index][3] == link
           and mark in items[index][2]):
        index += 1
    return index


def _code_span(content):
    longest = max((len(run) for run in re.findall(r"`+", content)), default=0)
    fence = "`" * (longest + 1)
    if content.startswith("`") or content.endswith("`") or (
            content.startswith(" ") and content.endswith(" ") and content.strip()):
        content = f" {content} "
    return f"{fence}{content}{fence}"


def _escape(char, previous, following, rest, *, line_start, table, in_link, dollar, tilde):
    if line_start and (char in "#>" or (char in "-+" and following in {"", " "})):
        return "\\" + char
    if char == "\\":
        return "\\\\" if following in _PUNCTUATION else char
    if char in "*`":
        return "\\" + char
    if char == "_":
        return char if previous.isalnum() and following.isalnum() else "\\_"
    if char in "[]":
        return "\\" + char if in_link or (char == "[" and _looks_like_link(rest)) else char
    if char == "<":
        return "\\<" if _HTML_LIKE.match(rest) or re.match(r"<[A-Za-z][A-Za-z0-9+.-]*:", rest) else char
    if char == "&":
        return "\\&" if _ENTITY.match(rest) else char
    if char == "|":
        return "\\|" if table else char
    if char == "$":
        return "\\$" if dollar else char
    if char == "~":
        return "\\~" if tilde else char
    if char == "!" and following == "[":
        return "\\!"
    return char


def _looks_like_link(rest):
    close = rest.find("]")
    return close != -1 and rest[close + 1:close + 2] in {"(", "["}
