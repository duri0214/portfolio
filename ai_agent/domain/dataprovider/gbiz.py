import re
import unicodedata

import httpx
from bs4 import BeautifulSoup


class GbizCorporateLookup:
    """候補番号の法人名と所在地を gBizINFO の公開情報で照合する。"""

    @staticmethod
    async def get_candidate(number: str) -> dict | None:
        """番号から法人の基本情報と公開されている事業情報を取得する。"""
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
                if label in {
                    "法人番号",
                    "本店所在地",
                    "従業員数",
                    "事業概要",
                    "業種",
                    "資本金",
                }:
                    value = parts[1].find("span", recursive=False)
                    fields[label] = (value if value is not None else parts[1]).get_text(
                        "", strip=True
                    )
                elif label == "企業ホームページ":
                    link = parts[1].find("a", href=True, recursive=False)
                    fields[label] = link.get_text("", strip=True) if link else ""

        if (
            name is None
            or number not in fields.get("法人番号", "")
            or not fields.get("本店所在地")
        ):
            return None
        return {
            "number": number,
            "company": name.get_text(strip=True),
            "location": fields["本店所在地"],
            "employees": fields.get("従業員数", ""),
            "business": fields.get("事業概要", ""),
            "industry": fields.get("業種", ""),
            "capital": fields.get("資本金", ""),
            "website": fields.get("企業ホームページ", ""),
            "url": url,
        }

    @staticmethod
    async def verify(number: str, company: str, location: str) -> str | bool | None:
        """番号・法人名と、指定があれば所在地を公的ページで照合する。"""
        if not isinstance(number, str) or not re.fullmatch(r"[0-9]{13}", number):
            return None
        candidate = await GbizCorporateLookup.get_candidate(number)
        if not candidate:
            return False

        def normalize(value):
            return "".join(unicodedata.normalize("NFKC", value).split())

        def company_name(value):
            value = normalize(value)
            if value.startswith("株式会社"):
                return value[len("株式会社") :]
            if value.endswith("株式会社"):
                return value[: -len("株式会社")]
            return value

        if (
            not company.strip()
            or not company_name(company)
            or company_name(candidate["company"]) != company_name(company)
            or (
                location.strip()
                and normalize(location) not in normalize(candidate["location"])
            )
        ):
            return None
        return candidate["url"]
