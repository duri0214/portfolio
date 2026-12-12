from pathlib import Path
from typing import Any, NotRequired, TypedDict

from dotenv import load_dotenv
from openai import OpenAI

from lib.llm.service.base import LlmService
from lib.llm.valueobject.completion import ChatResult
from lib.llm.valueobject.config import OpenAIResponsesConfig, OpenAiModel

LLM_BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(LLM_BASE_DIR / ".env")


class ResponsesRequestParams(TypedDict):
    """Responses APIへ送るリクエストの転送形式。"""

    model: OpenAiModel
    instructions: str
    input: str | list[dict[str, Any]]
    max_output_tokens: int
    store: bool
    reasoning: NotRequired[dict[str, Any]]
    text: NotRequired[dict[str, Any]]


class LlmResponsesService(LlmService):
    """OpenAI Responses APIへの共通リクエスト窓口。"""

    def __init__(self, config: OpenAIResponsesConfig):
        super().__init__()
        self.config = config
        self.client = OpenAI(
            api_key=config.api_key,
            timeout=config.timeout,
            max_retries=config.max_retries,
        )

    def retrieve_answer(
        self,
        *,
        instructions: str,
        input: str | list[dict[str, Any]],
        text: dict[str, Any] | None = None,
        store: bool = False,
    ) -> ChatResult:
        request: ResponsesRequestParams = {
            "model": self.config.model,
            "instructions": instructions,
            "input": input,
            "max_output_tokens": self.config.max_tokens,
            "store": store,
        }
        if self.config.reasoning_effort:
            request["reasoning"] = {"effort": self.config.reasoning_effort}
        if text is not None:
            request["text"] = text

        response = self.client.responses.create(**request)
        usage = getattr(response, "usage", None)
        return ChatResult(
            answer=response.output_text or "",
            metadata={
                "model": response.model,
                "usage": usage.to_dict() if usage else {},
            },
        )
