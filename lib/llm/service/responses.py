from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from lib.llm.service.base import LlmService
from lib.llm.valueobject.completion import ChatResult
from lib.llm.valueobject.config import OpenAIResponsesConfig
from lib.llm.valueobject.responses import ResponsesRequest, ResponsesRequestParams

LLM_BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(LLM_BASE_DIR / ".env")


class LlmResponsesService(LlmService):
    """OpenAI Responses APIへの共通リクエスト窓口。

    Attributes:
        config (OpenAIResponsesConfig): モデルとクライアント接続設定。
        client (OpenAI): Responses APIへ接続するクライアント。
    """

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
        request: ResponsesRequest,
    ) -> ChatResult:
        """実行要求をResponses APIへ送り、共通の結果型で返します。

        Args:
            request: APIへ渡す入力と出力形式。

        Returns:
            ChatResult: APIが生成したテキストと利用情報。
        """
        request_params: ResponsesRequestParams = {
            "model": self.config.model,
            "instructions": request.instructions,
            "input": request.input,
            "max_output_tokens": self.config.max_tokens,
            "store": request.store,
        }
        if self.config.reasoning_effort:
            request_params["reasoning"] = {"effort": self.config.reasoning_effort}
        if request.text is not None:
            request_params["text"] = request.text

        response = self.client.responses.create(**request_params)
        usage = getattr(response, "usage", None)
        return ChatResult(
            answer=response.output_text or "",
            metadata={
                "model": response.model,
                "usage": usage.to_dict() if usage else {},
            },
        )
