import re
import unicodedata

import httpx
from bs4 import BeautifulSoup


class GbizCorporateLookup:
    """候補番号の法人名と所在地を gBizINFO の公開情報で照合する。"""

    @staticmethod
    async def verify(number: str, company: str, location: str) -> str | None:
        """番号・正式名称・所在地が一致した場合のみ公的ページの URL を返す。"""
        if not isinstance(number, str) or not re.fullmatch(r"[0-9]{13}", number):
            return None
        url = f"https://info.gbiz.go.jp/hojin/ichiran?hojinBango={number}"
        try:
            async with httpx.AsyncClient(timeout=8, follow_redirects=False) as client:
                response = await client.get(url)
                response.raise_for_status()
        except httpx.HTTPError:
            return None
        document = BeautifulSoup(response.text, "html.parser")
        name = document.select_one("h1 span")
        fields = {}
        for row in document.select("div.row"):
            parts = row.find_all("p", recursive=False)
            if len(parts) >= 2:
                label = parts[0].get_text(strip=True)
                if label in {"法人番号", "本店所在地"}:
                    fields[label] = parts[1].get_text("", strip=True)

        def normalize(value):
            return "".join(unicodedata.normalize("NFKC", value).split())

        if (
            name is None
            or not company.strip()
            or not location.strip()
            or normalize(name.get_text(strip=True)) != normalize(company)
            or number not in fields.get("法人番号", "")
            or normalize(location) not in normalize(fields.get("本店所在地", ""))
        ):
            return None
        return url
