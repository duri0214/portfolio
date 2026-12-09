# LINE Bot 基盤

LINEメッセージの処理・ログと、Botの稼働状態を確認するヘルスチェック機能を提供します。

## メンテナンス

月次のログ整理は次の管理コマンドで実行します。

```bash
uv run --locked python manage.py monthly_cleanup_linebot_engine
```

## 関連記事

- [LINEからChatGPTと会話し、絵も描く](https://qiita.com/YoshitakaOkada/items/f51f52a8041439a1dbc9)
