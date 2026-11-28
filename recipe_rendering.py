import html
import re


_MARKDOWN_SPECIAL_CHARACTERS = re.compile(r"([\\`*_{}\[\]()#+\-.!|>~])")


def escape_markdown(text: str) -> str:
    html_escaped = html.escape(text, quote=False)
    return _MARKDOWN_SPECIAL_CHARACTERS.sub(r"\\\1", html_escaped)
