# 画面回帰テストの進捗

業務ルール、入力の境界、権限と HTTP 応答は Django テストで検証する。Playwright はブラウザでの表示、JavaScript、入力操作と画面遷移を代表的な利用経路で確認する。同じ利用経路を両方で扱う場合も、Django はサーバーの判断、Playwright は実際の画面操作を対象とする。

画面 URL と期待 HTTP 状態は各 `test_<アプリ>.py` の `cases` を参照する。`test_url_coverage.py` は API 専用アプリを除きアプリに画面テストファイルがあること、`exercise` は Django 管理画面を除く URL パターンについてテスト内でアクセスしたか `django_routes` に明示したことを確認する。`django_routes` は別途 Django テストで確認する非画面 URL の名前または具体的なパスであり、そのテストが存在・成功することは `exercise` 自体では保証しない。これらは各画面の認証状態や操作の網羅を意味しない。

ブラウザテストでは Bootstrap 5.3.0 の CSS と JavaScript を `fixtures/` の固定コピーで返し、その他の外部通信を遮断する。コピーはテンプレートの SRI と照合済みで、ライセンスは同ディレクトリに置く。外部フォントやアイコンは固定していないため、実環境と描画が完全に一致するわけではない。

| 対象 | 画面・応答 | 追加の操作・権限確認 | 未確認 |
| --- | --- | --- | --- |
| accounts | 登録・認証 URL | 仮登録・認証、ログイン失敗・成功、ログアウト | 実メール送信 |
| home | カタログと紹介画面 | 画像読み込み、全紹介リンクの遷移 | 各紹介画面からアプリへの操作 |
| jp_stocks | 注文・板 | 買い・売りの切替と注文の板への反映 | 入力エラー |
| taxonomy | 分類画面、非画面 URL は taxonomy/tests | 品種登録・編集・削除、候補画面の権限別導線 | 候補の生成・承認操作 |
| video_cue | 録画画面、非画面 URL は video_cue/tests.py | 権限別閲覧、固定動画のイベント移動・再生・停止・速度・位置変更 | 実際の録画データによる確認 |
| welfare_services | 施設・空き状況 | 年月の入力エラー・修正、空き状況の登録と同月の更新 | 外部データ取得 |
| securities | 画面の cases、予約 URL は securities/tests.py | 書類検索と行の表示・非表示 | 予約操作 |
| bank | 画面の cases、非画面 URL は bank/tests.py | 手入力・CSV による口座登録と一覧反映 | 認証・権限別状態 |
| linebot_engine | API のみ、linebot_engine/tests.py で確認 | 画面なし | POST の振る舞い |
| soil_analysis | 画面の cases、非画面 URL は soil_analysis/tests | 地図管理の権限別導線、定型コメントの登録・編集・削除 | その他の主要フォーム操作 |
| gmarker | 画面の cases、非画面応答は Django テスト | 中心座標の登録と再表示 | 地図・候補検索操作 |
| hospital | 画面の cases、非画面応答は Django テスト | 台帳の備考更新と詳細表示 | 登録・削除操作、権限別状態 |
| vietnam_research | 画面の cases、非画面応答は Django テスト | 記事のいいね追加・解除、ゲストとスタッフの銘柄追加導線 | ウォッチリストの登録操作、一般ユーザーの状態 |
| kokkai | 画面の cases、非画面 URL は Django テスト | 辞書管理の権限別導線 | 会議録検索・シナリオ操作 |
| ai_agent | 画面の cases、非画面 URL は Django テスト | 調査開始ボタンの権限別状態 | 調査の実行・結果操作 |
| rental_shop | 画面の cases、非画面 URL は Django テスト | 会社選択による担当者の切替、請求書登録 | カートの貸出確定・権限別状態 |
| llm_chat | 画面の cases、非画面 URL は llm_chat/tests | RAG 管理の権限別導線 | チャット送信、ゲスト用 ID 1 がない状態 |
| shopping | 画面の cases | 権限別店舗登録導線、数量入力から決済金額確認 | 商品登録、外部決済の完了 |
| apache_access | 画面の cases | 固定データによる権限別表示、取得失敗の説明 | 実ログ取得 |
| usa_research | 画面の cases | 決算登録・一覧反映・詳細遷移、未認証時のログイン遷移 | 他の決算入力条件 |

画像の基準との差分比較は未実施。CI の Ubuntu 24.04 で HOME を 1280×720、外部フォント遮断、アニメーション無効の条件で別プロセスから 2 回撮影し、一致するか確認する。画像は `playwright-results` に保存する。Windows の同条件では別プロセスの 2 枚が一致したが、異なる CI 実行間の安定性は未確認のため、基準画像としては採用していない。テストの実行方法と時間はルート README を参照する。
