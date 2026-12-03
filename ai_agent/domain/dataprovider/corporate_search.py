import http.client
import os
import re
import xml.etree.ElementTree as ET

from urllib.parse import urlencode
from django.conf import settings


class CorporateSearchError(Exception):
    """法人情報を取得できなかったことを表す。"""


class CorporateSearch:
    """国税庁法人番号システムで現行の法人情報を検索する。"""

    @staticmethod
    def search(name):
        """法人候補と検索結果の分割状況を返す。"""
        app_id = getattr(settings, "HOUJIN_BANGOU_APP_ID", "") or os.environ.get(
            "HOUJIN_BANGOU_APP_ID", ""
        )
        if not app_id:
            raise CorporateSearchError(
                "法人検索の設定がありません。管理者にお問い合わせください。"
            )
        try:
            query = urlencode(
                {"id": app_id, "name": name, "type": "12", "change": "0", "close": "0"}
            )
            connection = http.client.HTTPSConnection(
                "api.houjin-bangou.nta.go.jp", timeout=10
            )
            try:
                connection.request("GET", f"/4/name?{query}")
                response = connection.getresponse()
                if response.status != 200:
                    raise ValueError("unexpected response status")
                root = ET.fromstring(response.read())
            finally:
                connection.close()
            if root.tag != "corporations":
                raise ValueError("unexpected response")
            divided = int(root.findtext("divideSize", "1")) > 1
            candidates = []
            for item in root.findall("corporation"):
                number = item.findtext("corporateNumber", "")
                company = item.findtext("name", "")
                location = "".join(
                    item.findtext(part, "")
                    for part in ("prefectureName", "cityName", "streetNumber")
                )
                if (
                    re.fullmatch(r"[0-9]{13}", number)
                    and company
                    and location
                    and len(company) <= 100
                    and len(location) <= 100
                ):
                    candidates.append(
                        {
                            "corporate_number": number,
                            "company": company,
                            "location": location,
                        }
                    )
            return candidates, divided
        except (OSError, http.client.HTTPException, ET.ParseError, ValueError):
            raise CorporateSearchError(
                "法人情報を取得できませんでした。時間をおいて再検索してください。"
            ) from None
