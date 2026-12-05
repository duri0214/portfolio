# 画面回帰テストの進捗

URL ごとの具体的な入力と期待 HTTP 状態は各 `test_<アプリ>.py` の `cases` を参照する。`test_url_coverage.py` はアプリにテストファイルがあること、`exercise` は Django 管理画面を除く URL パターンにアクセスしたことを確認する。これらは各画面の認証状態や操作の網羅を意味しない。API・ダウンロードも URL の照合対象に含む。

| 対象 | 画面・応答 | 追加の操作・権限確認 | 未確認 |
| --- | --- | --- | --- |
| accounts | 登録・認証 URL | ログイン失敗、成功、ログアウト | 登録・有効化の正常操作 |
| home | カタログと紹介画面 | 画像読み込み、紹介リンク | 全リンクの遷移 |
| jp_stocks | 注文・板 | 注文登録と板への反映 | 売り注文・入力エラー |
| taxonomy | 分類画面と API | 既存階層での品種登録 | 編集・削除、管理操作と権限 |
| video_cue | 録画画面と媒体 | ゲスト・一般ユーザー・管理者の閲覧可否 | スタッフ単独権限、再生操作 |
| welfare_services | 施設・空き状況 | 空き状況の登録と同月の更新 | 入力エラー、外部データ取得 |
| ai_agent, apache_access, bank, gmarker | 各テストの cases | 未実施 | 主要操作、認証・権限別状態 |
| hospital, kokkai, linebot_engine, llm_chat | 各テストの cases | 未実施 | 主要操作、認証・権限別状態 |
| rental_shop, securities, shopping, soil_analysis | 各テストの cases | 未実施 | 主要操作、認証・権限別状態 |
| usa_research, vietnam_research | 各テストの cases | 未実施 | 主要操作、認証・権限別状態 |

画像比較は未実施。実行環境の固定と安定性を評価して必要な画面を選ぶ。テストの実行方法と時間はルート README を参照する。
