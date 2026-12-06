import logging
from abc import ABC, abstractmethod
from datetime import datetime

from django.core.exceptions import ObjectDoesNotExist
from django.db.models import F, FloatField
from django.db.models import QuerySet
from django.db.models.functions import Round

from vietnam_research.domain.repository.market import MarketRepository
from vietnam_research.domain.valueobject.line_chart import LineChartLayer
from vietnam_research.domain.valueobject.market import Rss, RssEntry
from vietnam_research.domain.valueobject.radar_chart import RadarChartLayer, Axis
from vietnam_research.models import Industry

MIN_FEE = 1320000
FEE_RATE = 0.022


class MarketAbstract(ABC):
    """
    マーケットデータプロバイダーの基底クラス。
    各市場（ベトナム、米国など）のデータ取得・加工のインターフェースを定義します。
    """

    def __init__(self):
        self.repository = MarketRepository()

    @abstractmethod
    def watchlist(self, **kwargs):
        pass

    @abstractmethod
    def calculate_transaction_fee(self, **kwargs):
        pass

    @abstractmethod
    def rss(self, json_data: dict) -> Rss:
        """
        Create a Rss instance from JSON object.
        Args:
            json_data: json dictionary.
        Returns:
            Instance of `Rss` dataclass.
        """
        pass


class NasdaqMarketDataProvider(MarketAbstract):
    """
    米国市場(Nasdaq)用のデータプロバイダー。
    （現在はプレースホルダーとしての実装）
    """

    def rss(self, json_data: dict) -> Rss:
        pass

    def watchlist(self) -> QuerySet:
        pass

    @staticmethod
    def calculate_transaction_fee(price_without_fees: float) -> float:
        pass


class VietnamMarketDataProvider(MarketAbstract):
    """
    ベトナム市場用のデータプロバイダー。
    リポジトリから取得した生データを、グラフ表示用（Chart.js等）や
    ビュー表示用のデータ構造に変換します。
    """

    def rss(self, json_data: dict) -> Rss:
        """RSSフィードの生データをRss値オブジェクトに変換します。"""
        entries = [
            RssEntry(
                title=item["title"],
                summary=item["summary"],
                link=item["link"],
                updated=datetime.strptime(item["updated"], "%Y-%m-%dT%H:%M:%S%z"),
            )
            for item in json_data["entries"]
        ]
        updated = datetime.strptime(
            json_data["feed"]["updated"], "%Y/%m/%d %H:%M:%S %z"
        )
        return Rss(entries, updated)

    def watchlist(self, user) -> QuerySet:
        """
        ウォッチリストを作成します

        Returns:
            QuerySet: Watchlistをベースに換算額などの計算を組み合わせたもの
        """
        return self.repository.watchlist(user)

    def vnindex_timeline(self) -> dict:
        """
        vn-indexのシンプルなYM時系列データセットを作成します

        Returns:
            dict: VN-Indexのタイムラインデータ
        See Also: https://www.chartjs.org/docs/latest/getting-started/
        """
        records = self.repository.vnindex_timeline()
        return {
            "labels": [record["Y"] + record["M"] for record in records],
            "datasets": [
                LineChartLayer(
                    label="VN-Index",
                    data=[record["closing_price"] for record in records],
                ).to_dict()
            ],
        }

    def vnindex_annual_layers(self) -> dict:
        """
        VN-INDEXの年ごとの推移をレイヤー化したデータセットを作成します。
        季節性（アノマリー）の分析に使用します。
        """
        datasets = []
        for year in self.repository.distinct_values("Y"):
            records = self.repository.vnindex_at_year(year)
            datasets.append(
                LineChartLayer(
                    label=year,
                    data=[record["closing_price"] for record in records],
                ).to_dict()
            )
        return {
            "labels": self.repository.distinct_values("M"),
            "datasets": datasets,
        }

    def iip_timeline(self) -> dict:
        """
        鉱工業生産指数のシンプルなYM時系列データセットを作成します。

        Returns:
            dict: IIPのタイムラインデータです。
        参照先: https://www.chartjs.org/docs/latest/getting-started/
        """
        records = self.repository.iip_timeline()
        return {
            "labels": [record.period.strftime("%Y%m") for record in records],
            "datasets": [
                LineChartLayer(
                    label="鉱工業生産指数",
                    data=[record.value for record in records],
                ).to_dict()
            ],
        }

    def cpi_timeline(self) -> dict:
        """
        消費者物価指数のシンプルなYM時系列データセットを作成します。

        Returns:
            dict: CPIのタイムラインデータです。
        参照先: https://www.chartjs.org/docs/latest/getting-started/
        """
        records = self.repository.cpi_timeline()
        return {
            "labels": [record.period.strftime("%Y%m") for record in records],
            "datasets": [
                LineChartLayer(
                    label="消費者物価指数",
                    data=[record.value for record in records],
                ).to_dict()
            ],
        }

    @staticmethod
    def calculate_transaction_fee(price_without_fees: float) -> float:
        """
        手数料を計算します
        Args:
            price_without_fees: 手数料を加味する前の価格
        Returns:
            float: 手数料 (契約価格の 2.2%) を返す。最低手数料を下回った場合は、最低手数料の1,200,000VND

        See Also: https://www.sbisec.co.jp/ETGate/?_ControlID=WPLETmgR001Control&_DataStoreID=DSWPLETmgR001Control&
        burl=search_foreign&cat1=foreign&cat2=vn&dir=vn%2F&file=foreign_vn_01.html
        """
        fees = price_without_fees * FEE_RATE

        return fees if fees > MIN_FEE else MIN_FEE

    def radar_chart(
        self,
        rec_type: str,
        months_dating_back: list,
        aggregate_field: str,
        aggregate_alias: str,
        denominator_field: str,
    ) -> list[RadarChartLayer]:
        """
        業種別の構成比（企業数や時価総額）を比較するためのレーダーチャート用データを生成します。
        """
        layers: list[RadarChartLayer] = []
        for m in months_dating_back:
            try:
                industry_field_sum = self.repository.sum_of_industry_field_for(
                    m, denominator_field
                )
                industry_records = self.repository.industry_records_for(
                    m, aggregate_field, aggregate_alias
                )
                industry_records = industry_records.annotate(
                    percent=Round(
                        F(aggregate_alias) / industry_field_sum * 100,
                        precision=2,
                        output_field=FloatField(),
                    )
                )

                layers.append(
                    RadarChartLayer(
                        name=f"{rec_type} {m}ヶ月前",
                        axes=[
                            Axis(
                                axis=industry_record["ind_name"],
                                value=industry_record["percent"],
                            )
                            for industry_record in industry_records
                        ],
                    )
                )

            except (Industry.DoesNotExist, ObjectDoesNotExist):
                logging.warning(
                    f"market_vietnam.py radar_chart() の{m}ヶ月は存在しないため、無視されました"
                )
                continue
            except ZeroDivisionError:
                logging.warning(
                    f"market_vietnam.py radar_chart() の{m}ヶ月は分母が0のため、無視されました"
                )
                continue

        return layers

    def uptrend(self) -> dict:
        """
        上昇トレンド銘柄を業種ごとにグルーピングしたデータを生成します。
        """
        uptrend = self.repository.annotated_uptrend()

        result = {}
        ind_names = self.repository.industry_names()
        for ind_name in ind_names:
            result[ind_name] = [x for x in uptrend if x["ind_name"] == ind_name]

        return result
