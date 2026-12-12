from abc import ABC, abstractmethod


class LlmService(ABC):
    """LLMサービスが共通して提供するインターフェース。"""

    @abstractmethod
    def retrieve_answer(self, **kwargs):
        """LLMから回答を取得します。"""
