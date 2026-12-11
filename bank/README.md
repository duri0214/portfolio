# 銀行明細管理

銀行ごとに異なるCSV取引明細を取り込み、元データを保持しながら集計・分析するアプリです。現在はMUFG普通預金のEco通帳CSVをアップロードし、明細の確認や生活費の集計を行えます。

## テストデータ

MUFG普通預金のサンプル明細は次のコマンドで生成します。

```bash
uv run --locked python manage.py generate_mufg_dummy_data --count 100
```
