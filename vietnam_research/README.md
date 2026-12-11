# ベトナム株価・統計の分析

ベトナム株価や業種別の推移を可視化し、FAOの食料需給やベトナム統計局の経済指標を確認する調査アプリです。株価の上昇判定は14日・7日・3日の期間ごとに回帰直線の傾きを計算し、すべての期間で傾きが正の銘柄を記録します。時系列データがない場合はチャートを生成しません。

## 主な管理コマンド

- `daily_import_market_data`、`daily_import_from_sbi`、`daily_import_from_vietkabu`: 市場データの取り込み
- `daily_industry_chart_and_uptrend`: 上昇判定とチャート生成
- `daily_industry_stacked_bar_chart`: 業種別積み上げチャート生成
- `monthly_fao_food_balance_chart`: FAO食料需給チャート生成
- `monthly_vietnam_statistics`: ベトナム統計局の経済指標取得
- `generate_industry_dummy_data`: 分析用サンプルデータ生成
