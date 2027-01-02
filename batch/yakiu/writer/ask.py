# 仕様: PRC-budget, PRC-morning
# 設計: ARC-services, ARC-guards
"""Claude API に、決めた形の返事を1回頼む。使った額を、そのたびに残す。"""

from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, Protocol
from uuid import uuid4

from anthropic import APIConnectionError, APIStatusError, WorkloadIdentityError

from yakiu.domain.spend import LIGHT_MODEL, MAIN_MODEL, Call, Level, Tokens, cost_of
from yakiu.writer.claude import NoIdentityError

if TYPE_CHECKING:
    from anthropic import Anthropic

# 考える分も入る。足りないと、返事が途中で切れる
MAX_TOKENS = 16_000
# つなぎの既定（60秒）では、長い文を書き終わらない
TIMEOUT_SECONDS = 300
NOTHING = Tokens(0, 0, 0, 0)

type Effort = Literal["low", "medium", "high"]


class NoWritingError(RuntimeError):
    """文を出せない。材料と計算だけを出す。"""


class StoppedWritingError(NoWritingError):
    """使った額が、止める線に届いた。"""


class UnusableReplyError(NoWritingError):
    """返事が、決めた形にならなかった。"""


class Ledger(Protocol):
    """使った額の帳簿。record は、同じ entry_id の記録があれば入れ替える。"""

    def level(self) -> Level: ...
    def record(self, call: Call) -> None: ...


@dataclass(frozen=True, slots=True)
class Pen:
    """文を書く道具。"""

    client: "Anthropic"
    ledger: Ledger
    main: str = MAIN_MODEL
    light: str = LIGHT_MODEL
    # 書き直しと失敗のわけと、その回数。文の中身は入れない
    misses: Counter[str] = field(default_factory=Counter)

    def level(self) -> Level:
        """止める線に届いていたら、例外にする。"""
        level = self.ledger.level()
        if level is Level.STOPPED:
            message = "AI の文に使った額が、止める線に届いた"
            self.misses["額が止める線に届いた"] += 1
            raise StoppedWritingError(message)
        return level


@dataclass(frozen=True, slots=True)
class Question[Reply]:
    """頼みごと。role はどの試合でも同じ文にする。控えが効いて、入力の額が下がるため。"""

    purpose: str
    role: str
    text: str
    shape: type[Reply]
    effort: Effort


def ask[Reply](pen: Pen, question: Question[Reply]) -> Reply:
    """1回だけ頼む。呼ぶ前に額の線を見る。

    呼ぶ前に、いちばん多い額を仮に残し、分かったら入れ替える。途中で打ち切られても、数え漏らさないため。
    """
    model = pen.light if pen.level() is Level.LIGHT else pen.main
    entry = uuid4().hex

    def record(tokens: Tokens) -> None:
        pen.ledger.record(Call(entry, question.purpose, model, tokens, cost_of(model, tokens)))

    record(Tokens(0, _most_tokens(question), 0, MAX_TOKENS))
    try:
        message = pen.client.with_options(timeout=TIMEOUT_SECONDS).messages.parse(
            model=model,
            max_tokens=MAX_TOKENS,
            system=[
                {"type": "text", "text": question.role, "cache_control": {"type": "ephemeral"}}
            ],
            messages=[{"role": "user", "content": question.text}],
            output_config={"effort": question.effort},
            output_format=question.shape,
        )
        used = message.usage
        tokens = Tokens(
            fresh=used.input_tokens,
            cache_write=used.cache_creation_input_tokens or 0,
            cached=used.cache_read_input_tokens or 0,
            output=used.output_tokens,
        )
    except (APIStatusError, WorkloadIdentityError) as error:
        # 断られた呼び出しと、合札をもらえずに呼べなかったものには、額がかからない
        record(NOTHING)
        raise _unusable(pen, question, type(error).__name__) from error
    except (APIConnectionError, ValueError, TypeError, AttributeError) as error:
        if isinstance(error.__cause__, NoIdentityError):
            record(NOTHING)
            raise _unusable(pen, question, "身分証をもらえない") from error
        # 返事が途中で切れたか、形に合わない。形の違う返事を SDK が読むと、型の例外になる。
        # 使った量を読めないので、仮の額のままにする
        raise _unusable(pen, question, type(error).__name__) from error
    record(tokens)
    if message.stop_reason != "end_turn" or message.parsed_output is None:
        raise _unusable(pen, question, str(message.stop_reason))
    return message.parsed_output


def _most_tokens(question: Question[object]) -> int:
    """1トークンは1バイトより短くならない。形の説明の分は、多めの決まった数で足す。"""
    return len((question.role + question.text).encode()) + 4_000


def _unusable(pen: Pen, question: Question[object], reason: str) -> UnusableReplyError:
    # 返事の中身は書かない。記録に残るため
    pen.misses[f"{question.purpose}: 返事を使えない（{reason}）"] += 1
    return UnusableReplyError(f"{question.purpose}の返事を使えない（{reason}）")
