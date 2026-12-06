# PythonとpyprojでUTM座標を変換し、土壌分析アプリで地図を確認する

## はじめに

古いUTM座標変換プログラムを調べたことをきっかけに、土壌分析アプリ soil_analysis に座標変換を追加しました。この記事では、UTMの読み方とPythonによる双方向変換、GPS機器の座標を地図につなぐ画面を紹介します。

## WGS84とUTMは何が違う？

UTMは、Garminのハンディナビや一部のGPSウォッチなどでも使える座標の表示形式です。デバイスの画面に表示された座標を地図で確認したいとき、緯度・経度とは何が違うのか気になりますよね。

WGS84は地球上の位置を表すための測地基準系です。緯度・経度は位置を角度で表し、UTMは地球をゾーンに分け、各ゾーンの位置を平面上の東距（E）と北距（N）でメートル単位に表します。ここで扱うのは、同じWGS84に基づく緯度・経度とUTMの表現の変換です。

UTMは通常、経度6度ごとに分けた1〜60のゾーンを使います。数値だけでは位置が決まらないため、測地系、ゾーン、半球も確認します。ゾーン境界をまたぐ点では座標の数値をそのまま比較できません。詳しくは[PROJのUTM解説](https://proj.org/en/stable/operations/projections/utm.html)を参照してください。

例えば `53S` の `53` はゾーン、`S` は緯度帯です。このSは南半球の略ではなく、北半球の緯度帯を表します。東距・北距も含めて入力元の表記を確認しましょう。

## pyprojとは

[pyproj](https://pyproj4.github.io/pyproj/stable/)は、地図投影や座標変換を扱うライブラリ [PROJ](https://proj.org/) をPythonから利用するためのライブラリです。UTM専用ではなく、さまざまな座標参照系の間で座標を変換できます。座標参照系とは、座標の数値を地球上の位置に対応付けるための基準です。

今回はpyprojの `Transformer` に変換元と変換先の座標参照系を指定し、WGS84の緯度・経度とUTM座標を相互に変換します。投影の計算はPROJに任せ、アプリ側ではゾーンや半球、入力値の検証を扱います。pyproj自体はほかの座標系も扱えますが、今回のsoil_analysisの変換機能はWGS84を対象にしています。

## GPS機器でUTMを使う場面

メートル単位の格子座標は、同じゾーン内で地図上の位置を読み取り、座標を共有するときに扱いやすい表現です。一方、ゾーンや測地系を取り違えると別の位置になります。UTMへの変換自体がGPSの測位精度を上げるわけではありません。

[Garminの説明](https://support.garmin.com/ja-JP/?faq=1qHybd7N680TUvf8ubaOR8)にはハンディナビでのUTM表示例があります。対応形式は機種の説明書で確認してください。画面の表示形式と出力ファイルの形式も別です。例えば[GPX 1.1](https://www.topografix.com/GPX/1/1/)の位置はWGS84の十進度の緯度・経度なので、UTM変換を経由せず地図に渡せます。

## pyprojで往復変換する

Python環境で次を実行してpyprojをインストールし、作業ディレクトリに `utm_example.py` を保存します。例はPROJの公開例と同じ北半球ゾーン32を使います。

```bash:console
python -m pip install pyproj
python utm_example.py
```

```python:utm_example.py
from pyproj import Transformer
from pyproj.enums import TransformDirection

transformer = Transformer.from_crs(4326, 32632, always_xy=True)
east, north = transformer.transform(12, 56, errcheck=True)
longitude, latitude = transformer.transform(
    east, north, direction=TransformDirection.INVERSE, errcheck=True
)
print(f"E={east:.2f}, N={north:.2f}")
print(f"経度={longitude:.6f}, 緯度={latitude:.6f}")
```

出力はおよそ `E=687071.44, N=6210141.33`、逆変換は経度12、緯度56です。`always_xy=True` により入力・出力を経度、緯度の順に揃えます。EPSG:4326はWGS84の緯度・経度、32632はWGS84の北半球UTMゾーン32です。別のゾーンや南半球では変換先の座標参照系を変更します。数値が期待と違う場合は緯度と経度の順序、ゾーン、半球、測地系を確認してください。

## soil_analysisでの実装

アプリでは `GeographicCoordinate`、`UtmZone`、`UtmCoordinate` に値と条件を持たせ、変換をサービスに分けています。`to_utm` は呼び出し側が指定したゾーンを使い、`from_utm` は座標に保持したゾーンを使います。北半球はEPSG 32600＋ゾーン番号、南半球は32700＋ゾーン番号を選びます。緯度経度から標準ゾーンを選ぶ `zone_for_coordinate` もあり、ノルウェーとスヴァールバルの例外も扱います。

ソースコード:

https://github.com/duri0214/portfolio/blob/master/soil_analysis/domain/service/utm.py

値の範囲や半球が不正なら例外になります。テストではPROJの北半球・南半球の公開例との比較、往復変換、ゾーン境界や不正値を確認しています。往復だけでは同じ誤りを両方向で繰り返す可能性があるため、公開値との比較も大切です。

## 地図と圃場の確認につなぐ

写真と圃場の紐づけ画面には「写真から圃場を探す」と「UTM座標を使う」のタブがあります。UTMタブではサンプル地点を選ぶか、グリッドゾーン・東距・北距を入力して緯度経度へ変換し、Googleマップで位置を開けます。

![東京タワーなどのUTMサンプルを選択できる座標変換画面](https://qiita-image-store.s3.ap-northeast-1.amazonaws.com/0/94562/aa220d6f-66cc-4d6f-a3a6-af2965fb87a6.png)

*UTM座標ツールのサンプル選択画面*

東京タワーのサンプルを選んで変換すると、緯度・経度とGoogleマップでピンを表示するリンクが現れます。

![東京タワーのUTMサンプルを緯度・経度に変換した結果](https://qiita-image-store.s3.ap-northeast-1.amazonaws.com/0/94562/b483482c-c32f-43e9-b6fe-56f31abb385d.png)

*サンプルUTM座標の変換結果*

GPSウォッチの座標を使うモードでは手入力のほか、音声入力にも対応します。認識した値を確認・修正してから変換できます。音声認識が利用できない環境では手入力を使います。

![グリッドゾーンと東距・北距の入力欄および音声入力ボタン](https://qiita-image-store.s3.ap-northeast-1.amazonaws.com/0/94562/3115e5da-1fdb-47f2-85ce-b2b924992d39.png)

*UTM座標の手入力・音声入力画面*

逆にGoogleマップからコピーした「緯度, 経度」を貼り付けると、機器へ転記できるグリッドゾーンと東距・北距を表示できます。

![緯度・経度をUTMグリッドゾーンと東距・北距に変換した結果](https://qiita-image-store.s3.ap-northeast-1.amazonaws.com/0/94562/721c5aed-443e-40c7-b4e7-033bb58d53f1.png)

*緯度・経度からUTMへの変換結果*

写真タブでは撮影地点から最寄りの登録圃場を探します。代表圃場の仮座標が海上を指していた問題は、都道府県庁所在地の代表点を用いたサンプルと明示する修正で対応しました。サンプルは実在する圃場を示すものではありません。地図のピンが表示されても、入力座標や登録データの正しさは別途確かめる必要があります。

今回の実装はWGS84を対象とし、旧測地系や任意の座標系の変換を提供するものではありません。機器やファイルの座標形式を確認し、必要な場合にUTM変換を使うことが出発点になります。
