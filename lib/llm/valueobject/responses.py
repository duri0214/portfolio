from dataclasses import dataclass
from typing import Any, NotRequired, TypedDict

from lib.llm.valueobject.config import OpenAiModel

ResponsesInput = str | list[dict[str, Any]]


class ResponsesRequestParams(TypedDict):
    """Responses APIへ渡すJSONリクエストの形式。

    Attributes:
        model (OpenAiModel): 使用するモデル。
        instructions (str): モデルへ渡す指示。
        input (ResponsesInput): モデルへ渡す内容。
        max_output_tokens (int): 出力可能な最大トークン数。
        store (bool): API側で応答を保存するかどうか。
        reasoning (dict[str, Any]): 推論設定。
        text (dict[str, Any]): 構造化出力などの形式指定。
    """

    model: OpenAiModel
    instructions: str
    input: ResponsesInput
    max_output_tokens: int
    store: bool
    reasoning: NotRequired[dict[str, Any]]
    text: NotRequired[dict[str, Any]]


@dataclass(frozen=True)
class ResponsesRequest:
    """Responses APIへ送る1回分の入力と出力形式を表す値オブジェクト。

    Attributes:
        instructions (str): モデルへ渡す指示。空文字は許可しない。
        input (ResponsesInput): テキスト、画像、PDFなどのモデル入力。
        text (dict[str, Any] | None): 構造化出力などの形式指定。
        store (bool): API側で応答を保存するかどうか。
    """

    instructions: str
    input: ResponsesInput
    text: dict[str, Any] | None = None
    store: bool = False

    def __post_init__(self) -> None:
        if not self.instructions.strip():
            raise ValueError("instructions must not be empty")
        if isinstance(self.input, str) and not self.input.strip():
            raise ValueError("input must not be empty")
        if isinstance(self.input, list) and not self.input:
            raise ValueError("input must not be empty")
