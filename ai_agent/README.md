# AI Agent Skill Chain Game

`ai_agent` は、プレイヤーのプリセットセリフを OpenAI Agents SDK の Agent が解釈し、必要な Skill Tool を選んで実行する小さな Skill Chain 型ゲームです。Tool の順番は画面に固定せず、Agent が結果を受け取りながら決定します。

## 現在の実行フロー

1. プレイヤーが3x3盤面から未解決の問題を選ぶ。
2. プレイヤーがプリセットセリフを選ぶ。
3. `GameAgentService` が問題・セリフ・利用可能なToolをAgentへ渡す。
4. `AgentExecutionService` がAgentのTool選択、実行結果、最終レポートを収集する。
5. Tool結果に応じて問題HPと経験値を更新し、完了した実行を履歴へ追加する。
6. SSEでTool単位の進行状況を表示し、完了後は履歴を再表示・リプレイする。

盤面には単一教科の問題3つ、科目横断の問題3つ、経験値ボーナス、休憩のイベントマスがあります。ゲーム状態は不変な `GameState` として扱い、Djangoセッションへ保存します。ゲーム状態をDBモデルやCookieへ保存したり、任意のシェルを実行したりはしません。

## 安全性

`SafetyPolicy` は、Agentへ渡る4つの境界を同じルールで確認します。

| 境界 | 確認内容 | 違反時の扱い |
| --- | --- | --- |
| 入力 | 空入力、最大500文字、危険な命令やプロンプト操作 | 実行前に `BLOCKED` |
| Tool引数 | JSONオブジェクト、サイズ上限、危険な命令 | Toolを呼ばず `BLOCKED` |
| Tool結果 | JSON化、サイズ上限、危険な内容 | 結果を公開せず `BLOCKED` |
| 最終出力 | JSON化、サイズ上限、危険な内容 | 出力を公開せず `BLOCKED` |

ゲーム固有のTool引数では、存在する問題IDだけを受け付け、選択中の問題以外を対象にできないようにします。SDKのガードレールに加えて、テスト用Runnerから抽出した履歴も実行サービスで再検証します。OpenAI Moderation APIとの連携は #310、RAG検索は #324 の責務として扱い、このアプリの決定的なローカル検証とは分離します。

## Skill Tool

`SkillToolCatalog` が画面表示名と実装名を対応付け、6個のFunction ToolをAgentへ登録します。

| 教科 | 表示名 | Function Tool名 |
| --- | --- | --- |
| 国語 | 読解分析 | `analyze_reading` |
| 国語 | 表現分析 | `analyze_expression` |
| 算数 | 計算 | `calculate` |
| 算数 | 数量比較 | `compare_quantities` |
| 理科 | 原因推論 | `infer_cause` |
| 理科 | 観察分析 | `analyze_observation` |

各Toolは `target_mondai_id` を受け取り、成功・失敗、ダメージ、経験値、残りHPを構造化して返します。解決済みの問題へのTool実行は失敗として記録され、問題と経験値は変更されません。

プリセットセリフには教科別の代表Tool Chainを定義しています。これはAgentの実行順を強制する設定ではなく、代表シナリオをテストで評価するための期待値です。

## 実行履歴とリプレイ

1回の実行は、次の値として保持されます。

- `AgentRun`: 入力、実行ID、ターン上限、開始・終了時刻、状態
- `ToolCall`: Agentが選択したTool名、引数、実行順
- `ToolResult`: Toolの結果、成功/失敗、結果順
- `Report`: 最終出力、Tool履歴、ターン数、エラー

完了した履歴はページ再読み込み後もセッションから復元できます。画面の「履歴をリプレイ」は保存済みのTool履歴を順番にハイライトする表示機能で、AgentやToolを再実行してゲーム状態を二重に更新することはありません。

## 主なクラス

- `GameState`: 盤面、問題、イベント、選択状態、経験値、履歴のスナップショット
- `GameService`: 問題・イベント・セリフの選択とSkill適用
- `SkillToolCatalog`: Toolの実装名、表示名、教科、効果、代表Chainの定義
- `GameToolSet`: ドメインサービスをSDK Function Toolへ変換するアダプター
- `GameAgentService`: ゲーム用Agentの構成、履歴変換、代表Chain評価
- `AgentExecutionService`: Runner委譲、ガードレール、Tool trace、タイムアウト、ターン上限の構造化
- `SafetyPolicy`: 入力、Tool引数、Tool結果、最終出力の決定的な検証

## テスト

```bash
python manage.py test ai_agent
```

ドメインテストでは、盤面とイベント、単一Tool、複数Tool Chain、プリセットセリフの代表Chain、Tool引数の制約を確認します。Agent実行テストでは、成功、失敗、ガードレール遮断、タイムアウト、ターン上限、ストリーミング途中失敗を確認します。画面テストでは、SSE、セッション復元、履歴の再表示、リプレイ導線を確認します。


## Tool使用率評価

管理者はゲーム画面から評価画面を開き、観測開始後のゲーム実行を期間・状態で絞り込めます。使用率は登録されていた実行のうち選択された実行の割合、構成比は全Tool呼出に占める割合、成功率は結果を観測できた呼出のうち成功した割合です。結果未観測は失敗に含めません。

実行ID、モデル、日時、状態、登録Tool、呼出ID・名前・順序・結果状態、代表Chain、取得できた利用量を保存します。入力、Tool引数、出力本文は保存しません。記録は管理者がDBから削除するまで保持し、既存セッションは移行しません。SSEで観測したイベントは逐次保存し、接続が閉じた実行は中断として残します。プロセス自体が停止した場合は実行中として残ります。

DDの実行側は `ObservationRepository.finish(run, "dd", model, tools, evidence=...)` へ出典を渡します。各出典は `kind`（`search` または `citation`）、`url`、`topic`、`call_id` を持ち、未確認項目は `kind: unconfirmed` と `topic` を渡します。クエリや認証情報を含むURLは保存できません。調査項目の充足率は、渡された実行・項目のうち最終引用がある割合で、情報源の妥当性や調査の完全性を保証しません。登録可能ドメインは同梱のPublic Suffix Listで判定します。DDの実行機能自体は #1093 の対象です。同期実行でSDKが失敗時の途中履歴を返さない場合、その履歴は未観測です。

## DD 調査

`DueDiligenceService.run()` は企業名・所在地・調査目的を受け、Agent が4種類の調査 Tool から選択します。各 Tool は Responses API の hosted web search を最大1回利用し、1実行の検索は最大4回、全体は90秒で打ち切ります。検索結果と最終引用を区別して観測記録へ渡します。認証情報またはクエリ付きの URL は Tool の出力から除外します。

検索で得られた URL は法人の同一性や内容を確認した証拠ではありません。検索結果は未確認として返し、モデルによる信用判定を出力しません。担当者が法人名・所在地と引用先を照合した後、`DueDiligenceService.assess()` に引用 URL と確認内容を指定すると、項目を「確認済み」または「懸念あり」に変更した実行結果を返します。引用のない項目や失敗した検索は判定できません。判定結果は戻り値にのみ含まれ、永続化されません。

法人番号の公式 API はアプリケーション ID が必要なため直接利用していません。国税庁の[法人番号システム Web-API](https://www.houjin-bangou.nta.go.jp/pc/webapi/) と、国土交通省の[建設業者の行政処分情報](https://www.mlit.go.jp/nega-inf/cgi-bin/search.cgi?E=&jigyoubunya=kensetugyousya)を情報源候補としています。後者の掲載範囲は過去5年であり、検索で見つからないことは処分がないことを意味しません。

## 取引先の公開情報調査

`/ai_agent/dd/` から管理者が企業名・所在地・目的を指定し、有料 Agent を実行できます。Web 検索は最大4回です。Tool の進捗を表示し、保存済みの観測記録を実行 ID で再表示します。出典と法人の一致は人が確認してください。入力本文は観測記録に保存しません。
