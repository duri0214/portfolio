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
    """

    topic: str
    call_id: str
    status: str
    conclusion: str
    corporate_number: str = ""
    corporate_url: str = ""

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
        return cls(topic, call_id, status, conclusion, number, url)
