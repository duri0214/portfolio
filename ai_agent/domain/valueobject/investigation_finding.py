import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit


@dataclass(frozen=True)
class InvestigationFinding:
    """一つの調査項目について、出典付きの表示内容を表す。

    Attributes:
        topic: 調査項目名。
        call_id: 根拠となる Tool 呼び出し ID。
        status: 情報を取得できたか、情報不足か。
        conclusion: 160文字以内の調査結果。
        corporate_number: 公的出典と一致した13桁の法人番号、または空文字。
        corporate_url: 法人番号に対応する公的出典 URL、または空文字。
        news_kind: 報道または企業発表の区分。
        news_summary: 報道・企業発表の要点、または空文字。
        news_url: 報道・企業発表の出典 URL、または空文字。
        reputation_summary: 口コミ・評判の要点、または空文字。
        reputation_url: 口コミ・評判の出典 URL、または空文字。
    """

    topic: str
    call_id: str
    status: str
    conclusion: str
    corporate_number: str = ""
    corporate_url: str = ""
    news_kind: str = "none"
    news_summary: str = ""
    news_url: str = ""
    reputation_summary: str = ""
    reputation_url: str = ""

    @classmethod
    def from_payload(cls, topic, call_id, payload, citations):
        """構造化回答と引用を検証し、表示可能な結果を作る。"""
        if not isinstance(payload, dict) or payload.get("status") not in {
            "found",
            "insufficient",
        }:
            raise ValueError("調査結果の状態が不正です")
        conclusion = payload.get("conclusion")
        if isinstance(conclusion, str):
            conclusion = re.sub(
                r"\s*\[([^\]]+)\]\(https?://[^\s)]+\)", "", conclusion
            ).strip()
        if (
            not isinstance(conclusion, str)
            or not conclusion.strip()
            or len(conclusion) > 160
        ):
            raise ValueError("調査結果は160文字以内で指定してください")
        if re.search(r"https?://|[<>\[\]`*#]|[\r\n]", conclusion):
            raise ValueError("調査結果にはプレーンテキストを指定してください")
        number = payload.get("corporate_number", "")
        if not isinstance(number, str) or (
            number and not re.fullmatch(r"[0-9]{13}", number)
        ):
            raise ValueError("法人番号は13桁で指定してください")
        url = ""
        if number and topic == "法人実在性" and payload["status"] == "found":
            for citation in citations:
                parts = urlsplit(citation)
                if parts.hostname == "info.gbiz.go.jp" and parse_qs(parts.query).get(
                    "hojinBango"
                ) == [number]:
                    url = citation
                    break
        if not url:
            number = ""
        status = payload["status"]
        if topic == "法人実在性" and not number:
            status = "insufficient"
        if topic == "法人実在性":
            conclusion = (
                "公的情報で該当法人を確認しました。"
                if number
                else "法人番号を確認できませんでした。"
            )
        news_kind = "none"
        news_summary, news_url = "", ""
        reputation_summary, reputation_url = "", ""
        if topic == "報道・評判":
            news_summary, news_url = cls._sourced_summary(payload, "news", citations)
            if news_summary and payload.get("news_kind") in {"news", "press_release"}:
                news_kind = payload["news_kind"]
                if urlsplit(news_url).hostname in {"prtimes.jp", "www.prtimes.jp"}:
                    news_kind = "press_release"
            else:
                news_summary, news_url = "", ""
            reputation_summary, reputation_url = cls._sourced_summary(
                payload, "reputation", citations
            )
            if not news_summary and not reputation_summary:
                status = "insufficient"
        return cls(
            topic,
            call_id,
            status,
            conclusion,
            number,
            url,
            news_kind,
            news_summary,
            news_url,
            reputation_summary,
            reputation_url,
        )

    @staticmethod
    def _sourced_summary(payload, prefix, citations):
        """根拠がある短い平文だけを、その項目の出典とともに返す。"""
        text = payload.get(f"{prefix}_summary", "")
        url = payload.get(f"{prefix}_url", "")
        if not isinstance(text, str) or not isinstance(url, str):
            return "", ""
        text = text.strip()
        if (
            not text
            or len(text) > 160
            or re.search(r"https?://|[<>\[\]`*#]|[\r\n]", text)
        ):
            return "", ""
        if not url or url not in citations:
            return "", ""
        return text, url
