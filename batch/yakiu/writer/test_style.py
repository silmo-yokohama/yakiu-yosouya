# 仕様: PRC-writing, PRC-pick
# 設計: ARC-guards
"""選手も数字も、全部架空。"""

import pytest

from yakiu.writer.style import Passage, length, style_problems, tidy


def _problems(*texts: str, limit: int | None = None, marks: bool = False) -> str:
    passages = [Passage("x", t, limit=limit, marks=marks) for t in texts]
    return " / ".join(x.text for x in style_problems(passages))


def test_空白と印は字数に数えない() -> None:
    assert length("*ここが* 大事\nや") == 6


def test_長さを超えたら見つける() -> None:
    assert not _problems("あ" * 80, limit=80)
    assert "81字" in _problems("あ" * 81, limit=80)


@pytest.mark.parametrize(
    ("text", "found"),
    [
        (" \n", "文がない"),
        ("負けたンゴ", "ンゴ"),
        ("反省しとる", "反省"),
        ("オッズ見てみ", "オッズ"),
        ("<b>大事</b>", "HTML"),
        ("架空さんが投げる", "さん"),
        ("*大事* や", "使えない"),
    ],
)
def test_機械で分かる決まりを見る(text: str, found: str) -> None:
    assert found in _problems(text)


@pytest.mark.parametrize(
    "text", ["お客さんも帰るわ", "皆さん見とる?", "草野球ちゃうぞ", "ドミンゴ投手が来る"]
)
def test_決まりに合う言葉は通す(text: str) -> None:
    assert not _problems(text, text)


def test_色の印は1行の中で閉じる() -> None:
    assert not _problems("*ここ* や\n次の行", marks=True)
    assert "閉じていない" in _problems("*ここ\nや*", marks=True)


def test_草は1試合に1回まで() -> None:
    assert not _problems("外して草", "ええやん")
    assert "草" in _problems("外して草", "また外して草")
    assert "草" in _problems("こんなん草や", "草不可避")


def test_語尾がやでばかりなら見つける() -> None:
    assert not _problems("勝つやで\n打つわ\n抑えるやろ\nせやな\n頼むで")
    assert "やで" in _problems("勝つやで\n打つやで\n抑えるやろ\nせやな\n頼むで")


def test_句点は改行に直す() -> None:
    assert tidy("勝つわ。たぶんな。") == "勝つわ\nたぶんな"
    assert tidy("「打つ。」らしい") == "「打つ」らしい"
