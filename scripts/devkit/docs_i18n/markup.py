"""The reST markup a translation must keep: inline literals, role names and the targets of cross-references,
substitutions, link targets, named references and backslash escapes (``\\_``). The words around them are the
translator's.

    kept("Press ``Ctrl+Z``; see :doc:`flying`.") == kept("Pulse ``Ctrl+Z``; ver :doc:`flying`.")
"""

from __future__ import annotations

import io
import re
import unicodedata
from collections import Counter

from docutils import nodes
from docutils.core import publish_doctree

__all__ = ["kept", "differs", "unclosed", "repaired"]

_LITERAL = re.compile(r"``.+?``")
#: :role:`content` (the role may have a domain: :py:class:)
_ROLE = re.compile(r":([\w.+-]+(?::[\w.+-]+)?):`([^`]*)`")
#: a backslash escape outside literals (``flight\_band``): a doubled backslash would show
_ESCAPE = re.compile(r"\\+(?! ).?")      # not "\\ " (an escaped space renders as nothing)
_SUBSTITUTION = re.compile(r"(?<![\w|])\|[^|\s][^|]*\|(?![\w|])")
#: `text <target>`_ / `text <target>`__ (the target), `name`_ (a named reference: the name)
_LINK = re.compile(r"`([^`<]*?)\s*<([^>]+)>`__?|`([^`<]+)`_(?!_)")
#: roles whose content is words to translate (a label as the reader sees it)
TEXT_ROLES = {"guilabel", "menuselection", "abbr", "term", "dfn", "sub", "sup", "emphasis", "strong"}
#: roles whose `text <target>` form has a translatable text but a fixed target
REFERENCE_ROLES = {"ref", "doc", "numref", "download", "any", "std:ref", "std:doc"}


def kept(text: str) -> Counter:
    """The markup of ``text`` a translation keeps as is (a multiset)."""
    out: Counter = Counter(_LITERAL.findall(text))
    rest = _LITERAL.sub(" ", text)
    for role, content in _ROLE.findall(rest):
        if role in TEXT_ROLES:
            out[f":{role}:"] += 1
        elif role in REFERENCE_ROLES and content.rstrip().endswith(">") and "<" in content:
            out[f":{role}:<{content.rsplit('<', 1)[1].rstrip('>').strip()}>"] += 1
        else:
            out[f":{role}:`{content}`"] += 1
    rest = _ROLE.sub(" ", rest)
    out.update(_SUBSTITUTION.findall(rest))
    for _text, target, name in _LINK.findall(rest):
        out[f"<{target.strip()}>" if target else f"`{name}`_"] += 1
    out.update(_ESCAPE.findall(_LINK.sub(" ", rest)))
    return out


def differs(source: str, translation: str) -> str:
    """Why ``translation`` breaks the markup of ``source`` ("" when it keeps it)."""
    a, b = kept(source), kept(translation)
    if a == b:
        return ""
    lost, added = sorted((a - b).elements()), sorted((b - a).elements())
    return "; ".join(filter(None, [f"lost {', '.join(lost)}" if lost else "",
                                   f"added {', '.join(added)}" if added else ""]))


#: docutils' words for inline markup it could not close (a start-string with no end-string)
_UNCLOSED = "start-string without end-string"
#: inline markup as written: ``literal``, :role:`text`, **strong**, *emphasis*, `text <target>`_ / `name`_
_INLINE = re.compile(r"``.+?``|:[\w.+-]+(?::[\w.+-]+)?:`[^`]*`|\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`__?")


def unclosed(text: str) -> int:
    """How much inline markup of ``text`` does not work: markup docutils cannot close, and markup characters (``*``,
    `````) left in the shown words. A language without spaces between words writes markup touching letters,
    which reST does not allow."""
    err = io.StringIO()
    tree = publish_doctree(text, settings_overrides={"report_level": 2, "halt_level": 5, "warning_stream": err})
    shown = (t for t in tree.findall(nodes.Text)
             if not isinstance(t.parent, (nodes.literal, nodes.system_message)) and not _in_message(t))
    touching = sum(1 for m in _INLINE.finditer(text)
                   if m.end() < len(text) and _touches(text[m.end()]) or m.start() and text[m.start() - 1].isalnum())
    return (err.getvalue().count(_UNCLOSED) + touching
            + sum(t.astext().count("*") + t.astext().count("`") for t in shown))


def _touches(after: str) -> bool:
    """Whether markup followed by ``after`` stays open (reST wants a space or closing punctuation there)."""
    return after.isalnum() or unicodedata.category(after) == "Ps"


def _in_message(node) -> bool:
    while node is not None:
        if isinstance(node, (nodes.system_message, nodes.problematic)):
            return True
        node = node.parent
    return False


def repaired(text: str) -> str:
    """``text`` with an escaped space (``\\ ``, shown as nothing) between each inline markup and a letter it
    touches, when that closes more markup and keeps the rest; else ``text`` as it is."""
    before = unclosed(text)
    if not before:
        return text
    out, last = [], 0
    for m in _INLINE.finditer(text):
        a, b = m.start(), m.end()
        out.append(text[last:a])
        if a and not text[a - 1].isspace() and text[a - 1] not in "\\([{<'\"":
            out.append("\\ ")
        out.append(text[a:b])
        if b < len(text) and _touches(text[b]):
            out.append("\\ ")
        last = b
    out.append(text[last:])
    fixed = "".join(out)
    return fixed if unclosed(fixed) < before and kept(fixed) == kept(text) else text
