# 画面回帰テストの進捗

業務ルール、入力の境界、権限と HTTP 応答は Django テストで検証する。Playwright はブラウザでの表示、JavaScript、入力操作と画面遷移を代表的な利用経路で確認する。同じ利用経路を両方で扱う場合も、Django はサーバーの判断、Playwright は実際の画面操作を対象とする。

URL ごとの具体的な入力と期待 HTTP 状態は各 `test_<アプリ>.py` の `cases` を参照する。`test_url_coverage.py` は API 専用アプリを除きアプリに画面テストファイルがあること、`exercise` は Django 管理画面を除く URL パターンについてテスト内でアクセスしたか `django_routes` に明示したことを確認する。`django_routes` は別途 Django テストで確認する非画面 URL の名前または具体的なパスであり、そのテストが存在・成功することは `exercise` 自体では保証しない。画面は Playwright、移行途中の API・ダウンロードの応答は Django テストクライアントで確認する。これらは各画面の認証状態や操作の網羅を意味しない。非画面の応答確認の各アプリの Django テストへの整理は未完了。

| 対象 | 画面・応答 | 追加の操作・権限確認 | 未確認 |
| --- | --- | --- | --- |
| accounts | 登録・認証 URL | ログイン失敗、成功、ログアウト | 登録・有効化の正常操作 |
| home | カタログと紹介画面 | 画像読み込み、紹介リンク | 全リンクの遷移 |
| jp_stocks | 注文・板 | 注文登録と板への反映 | 売り注文・入力エラー |
| taxonomy | 分類画面、非画面 URL は taxonomy/tests | 既存階層での品種登録 | 編集・削除、管理操作と権限 |
| video_cue | 録画画面、非画面 URL は video_cue/tests.py | ゲスト・一般ユーザー・管理者の閲覧可否 | スタッフ単独権限、再生操作 |
| welfare_services | 施設・空き状況 | 空き状況の登録と同月の更新 | 入力エラー、外部データ取得 |
| securities | 画面の cases、予約 URL は securities/tests.py | 未実施 | 主要操作、認証・権限別状態 |
| bank | 画面の cases、非画面 URL は bank/tests.py | 未実施 | 主要操作、認証・権限別状態 |
| linebot_engine | API のみ、linebot_engine/tests.py で確認 | 画面なし | POST の振る舞い |
| soil_analysis | cases のうちサンプル Excel は Django テスト | 未実施 | その他の非画面 URL の移行、主要操作、認証・権限別状態 |
| hospital, vietnam_research, gmarker | 画面の cases、非画面応答は各 Django テスト | 未実施 | 主要操作、認証・権限別状態 |
| ai_agent, apache_access | 各テストの cases | 未実施 | 主要操作、認証・権限別状態 |
| kokkai, llm_chat | 各テストの cases | 未実施 | 主要操作、認証・権限別状態 |
| rental_shop, shopping | 各テストの cases | 未実施 | 主要操作、認証・権限別状態 |
| usa_research | 各テストの cases | 未実施 | 主要操作、認証・権限別状態 |

画像比較は未実施。実行環境の固定と安定性を評価して必要な画面を選ぶ。テストの実行方法と時間はルート README を参照する。
