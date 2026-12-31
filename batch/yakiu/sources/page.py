# 設計: ARC-services
"""取得元のページを、決めた形で読むための道具。形が違えば、埋めずに失敗する。"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from html.parser import HTMLParser

# 閉じる印のない要素
VOID = frozenset({"area", "base", "br", "col", "hr", "img", "input", "link", "meta", "source"})


class PageError(ValueError):
    """ページの形が、決めた形と違う。その回の更新を止める。"""


@dataclass(slots=True)
class Node:
    """ページの要素1つ。"""

    tag: str
    attrs: dict[str, str]
    children: list["Node | str"] = field(default_factory=list)

    def walk(self) -> Iterator["Node"]:
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.walk()

    def find_all(self, tag: str = "", *, id_: str = "", class_: str = "") -> list["Node"]:
        return [
            node
            for node in self.walk()
            if (not tag or node.tag == tag)
            and (not id_ or node.attrs.get("id") == id_)
            and (not class_ or class_ in node.attrs.get("class", "").split())
        ]

    def one(self, tag: str = "", *, id_: str = "", class_: str = "") -> "Node":
        """ちょうど1つあるはずの要素。なくても、2つあっても失敗する。"""
        found = self.find_all(tag, id_=id_, class_=class_)
        if len(found) != 1:
            message = f"{tag or '要素'} {id_ or class_} が1つのはずが{len(found)}個ある"
            raise PageError(message)
        return found[0]

    def cells(self) -> list["Node"]:
        """表の行の、すぐ下のます。ますの中の表は入れない。"""
        return [
            child
            for child in self.children
            if isinstance(child, Node) and child.tag in ("td", "th")
        ]

    def text(self) -> str:
        """空白をまとめた文字。"""
        return " ".join(self._raw().split())

    def tight(self) -> str:
        """空白を全部取った文字。取得元が、字の幅をそろえるために空白を入れるため。"""
        return "".join(self._raw().split())

    def _raw(self) -> str:
        # ますの境目で文字がくっつかないように、要素の間は空ける
        return " ".join(
            child if isinstance(child, str) else child._raw()  # noqa: SLF001 同じクラスの中
            for child in self.children
        )


class _Builder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("", {})
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, {name: value or "" for name, value in attrs})
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.stack[-1].children.append(Node(tag, {name: value or "" for name, value in attrs}))

    def handle_endtag(self, tag: str) -> None:
        for depth in range(len(self.stack) - 1, 0, -1):
            if self.stack[depth].tag == tag:
                del self.stack[depth:]
                return

    def handle_data(self, data: str) -> None:
        self.stack[-1].children.append(data)


def parse(html: str) -> Node:
    """ページを要素の木にする。"""
    builder = _Builder()
    builder.feed(html)
    builder.close()
    return builder.root


def number(text: str, what: str) -> int:
    """数字だけの文字。空でも、ほかの字が混ざっていても失敗する。"""
    if not re.fullmatch(r"[0-9]+", text):
        message = f"{what}が数字ではない"
        raise PageError(message)
    return int(text)


def player_id(node: Node) -> str:
    """選手のリンクから番号を取る。"""
    links = node.find_all("a")
    found = (
        re.fullmatch(r"/bis/players/([0-9]+)\.html", links[0].attrs.get("href", ""))
        if (len(links) == 1)
        else None
    )
    if not found:
        message = "選手のリンクの形が違う"
        raise PageError(message)
    return found[1]
