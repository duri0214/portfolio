import asyncio
from unittest.mock import AsyncMock, patch

import httpx
from django.test import SimpleTestCase

from ai_agent.domain.dataprovider.gbiz import GbizCorporateLookup


class GbizCorporateLookupTest(SimpleTestCase):
    def test_requires_matching_number_name_and_location(self):
        """入力: 公的ページの番号・名称・所在地。処理: 候補を照合。期待値: すべて一致した場合だけ URL を返す。"""
        html = """<h1><span>株式会社ツルハ</span></h1>
          <div class="row"><p>法人番号</p><p>1010001125315</p></div>
          <div class="row"><p>本店所在地</p><p><span>東京都港区芝浦１丁目</span><span>（<a>法人番号公表サイト</a>）</span></p></div>
          <div class="row"><p>従業員数</p><p><span>10,130人</span><span>（<a>出典</a>）</span></p></div>
          <div class="row"><p>事業概要</p><p><span>ホームセンターの経営</span></p></div>
          <div class="row"><p>業種</p><p><span>小売業</span></p></div>
          <div class="row"><p>資本金</p><p><span></span></p></div>
          <div class="row"><p>企業ホームページ</p><p><a href="https://example.com"><span>https://example.com</span></a></p></div>"""
        url = "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1010001125315"
        response = httpx.Response(200, text=html, request=httpx.Request("GET", url))
        client = AsyncMock()
        client.__aenter__.return_value.get.return_value = response
        with patch(
            "ai_agent.domain.dataprovider.gbiz.httpx.AsyncClient", return_value=client
        ):
            candidate = asyncio.run(GbizCorporateLookup.get_candidate("1010001125315"))
            self.assertEqual(candidate["location"], "東京都港区芝浦１丁目")
            self.assertEqual(candidate["employees"], "10,130人")
            self.assertEqual(candidate["business"], "ホームセンターの経営")
            self.assertEqual(candidate["industry"], "小売業")
            self.assertEqual(candidate["capital"], "")
            self.assertEqual(candidate["website"], "https://example.com")
            self.assertEqual(
                asyncio.run(
                    GbizCorporateLookup.verify(
                        "1010001125315", "株式会社ツルハ", "東京都港区"
                    )
                ),
                url,
            )
            self.assertEqual(
                asyncio.run(GbizCorporateLookup.verify("1010001125315", "ツルハ", "")),
                url,
            )
            self.assertIsNone(
                asyncio.run(
                    GbizCorporateLookup.verify(
                        "1010001125315", "株式会社別会社", "東京都港区"
                    )
                )
            )
            self.assertIsNone(
                asyncio.run(
                    GbizCorporateLookup.verify(
                        "1010001125315", "株式会社ツルハ", "大阪府大阪市"
                    )
                )
            )
            self.assertIs(
                asyncio.run(
                    GbizCorporateLookup.verify(
                        "1010001125316", "株式会社ツルハ", "東京都港区"
                    )
                ),
                False,
            )
            self.assertIsNone(
                asyncio.run(
                    GbizCorporateLookup.verify(
                        "invalid", "株式会社ツルハ", "東京都港区"
                    )
                )
            )

    def test_external_failure_remains_unconfirmed(self):
        """入力: 公的サイトの通信エラー。処理: 法人番号を照合。期待値: 確認できず URL を返さない。"""
        client = AsyncMock()
        client.__aenter__.return_value.get.side_effect = httpx.ConnectError(
            "unavailable"
        )
        with patch(
            "ai_agent.domain.dataprovider.gbiz.httpx.AsyncClient", return_value=client
        ):
            self.assertIs(
                asyncio.run(
                    GbizCorporateLookup.verify(
                        "1010001125315", "株式会社ツルハ", "東京都港区"
                    )
                ),
                False,
            )
