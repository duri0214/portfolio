---
apply: always
---

# ポートフォリオ共通業務ルール (Portfolio Common Rules)

## Git/GitHub 操作
- GitHub API、GitHub Contents API、MCP のファイル更新系ツールなどで、リモートブランチ上のファイルを直接作成・更新・削除しない。
- 変更は必ずローカル作業ツリーで編集し、`git add`、`git commit`、`git push`、PR 作成の通常フローで反映する。
- `git commit --amend` や `git push --force` / `git push --force-with-lease` による履歴上書きは原則禁止する。PR作成後の修正や追加対応は、新しいコミットとして履歴を残す。
- 履歴上書きが必要な場合は、ユーザーから明示的な許可を得て、理由と影響範囲を作業報告に残す。
- コード修正やルール・ドキュメント修正を行った場合は、必要な確認（フォーマット、関連テスト、差分確認など）を通したうえで、ユーザーが明示的に `commit不要`・`push不要`・`PR不要`・`まだコミットしない` と指示していない限り、確認待ちせずコミット、push、PR 作成まで進める。
- コミット前の確認手順、失敗時の扱い、PR 作成時の本文・メタ情報設定は、`AGENTS.md` の常用フローに従う。作成可能な状態なら本文提示だけで止めず、追加確認なしで PR 作成または更新まで進める。
- `git add`、`git commit`、`git push`、`git checkout`、`git reset` などが失敗した場合は、API 等で迂回せず、原因を切り分けてユーザーに確認する。
- Issue/PR の作成、本文更新、コメント、メタ情報更新、状態確認などの GitHub 操作は、普段使っている `gh` CLI を使う。
- GitHub App、MCP の GitHub 更新系ツール、`gh` CLI を介さない API クライアントで Issue/PR を作成・更新・コメントしない。権限差や挙動差でチケット重複・意図しない更新が起きるため。
- GitHub のネイティブ Issue status は、利用中の `gh` CLI が `gh issue edit` で設定できない場合に限り、公式 REST API を `gh api` で操作する。Issue status の状態確認も同 API を使い、GitHub App/MCP などへ切り替えない。
- `gh` で GitHub 操作が失敗した場合も、API 等で迂回せず、原因を切り分けてユーザーに確認する。
- PRレビューコメントの指摘を修正した場合は、PR全体への新規コメントではなく、原則として元のレビューコメントに対する返信として `gh` でコメントする。レビューコメント対応の詳細手順は `review` スキルに従う。

## GitHub Issue status と Project Status
- Issue の `state`（open/closed）、`state_reason`（completed/not_planned/duplicate/reopened）、ネイティブ `status`、Project item の `Status` フィールドは別の値として扱う。Project の列名や `gh issue view --json projectItems` の結果からネイティブ status を推測しない。
- Issue statuses は public preview で追加・変更される。現在の選択肢は `gh api repos/<owner>/<repo>/planning-statuses` で確認する。`gh issue view --json status` が使えない `gh` CLI では、`gh api repos/<owner>/<repo>/issues/<番号> --jq '{state,state_reason,status}'` でネイティブ status を確認する。
- `planning-statuses` が `404` を返すリポジトリではネイティブ Issue status が利用できないため、更新を試さず Issue の `state` / `state_reason` と Project Status で運用する。`404` 以外の失敗は原因を調べ、未確認のまま続行しない。
- 通常の作業段階は `Todo` → `In progress` → `In review` → `Done`。起票時は `Todo`、着手時は `In progress`、レビュー開始時は `In review`、完了時は `Done` にする。Issue を再オープンした場合は `Todo` に戻す。
- GitHub は担当者の割り当て、PR のレビュー開始、再オープンなどでネイティブ status を自動変更することがある。自動遷移後も通常フローの段階に合っているか確認し、必要なら更新する。`Backlog` はこの運用の通常段階に含めない。
- `Done` は通常の完了状態で Issue を完了理由で閉じる。計画なしや重複によるクローズは例外としてネイティブ status の `Not planned` / `Duplicate` を使い、`state_reason` も確認する。
- Project の `Status` はネイティブ Issue status とは別フィールドなので、利用可能な場合は両方を同じ作業段階に更新する。`yoshi` Project の選択肢は `Todo`、`In progress`、`In review`、`Done`。PR の Project item もリンク先 Issue と同じ段階にする。
- Issue を再オープンしたときに Project item がアーカイブ済みで、再び作業対象として表示すべき場合は、Project item を復元してから Project Status を更新する。アーカイブ済み item はそのまま編集できないため、意図せずアーカイブ解除しないよう状態を確認する。
- `yoshi` Project では「Item added to project」（2件）、「Item closed」、「Item reopened」、「Pull request merged」の built-in workflow が有効。GraphQL で名前と有効状態は確認できるが、個別の遷移設定と Issue status 同期の内容は確認できないため、自動同期を前提にせず Issue と Project item の値を再取得する。
- ネイティブ status の更新は `gh api repos/<owner>/<repo>/issues/<番号> --method PATCH -f status="In progress"` のように行い、`state` と `state_reason` を含めて反映を確認する。`Duplicate` にする場合は重複先も指定する。ステータス更新で Issue が意図せず閉じたり再オープンした場合は、原因を確認して状態を戻す。

## レスポンスエラーの可視化
- API・外部サービス・画面処理で発生したエラーを、302などのリダイレクトや成功レスポンスに置き換えて握りつぶさない。
- エラーの種類に応じたHTTPステータスを返し、画面では利用者が原因と次の対応を判断できるメッセージを表示する。
- 外部サービスの詳細なエラーはサーバーログに記録し、利用者向けメッセージには秘密情報や不要な内部情報を含めない。

## 手順書とコマンド例
- 運用手順では、コマンドや設定値だけでなく、その操作を行う理由と結果を読者が判断できるように書く。記録・バックアップ・退避・確認の各操作は、何に使うか、何を確認するかを近くに示す。
- 条件付きの操作は、条件の確認と後続操作を別の手順・コードブロックに分ける。条件が満たされないときに後続コマンドまで実行される並びにしない。
- コードブロック内のコメントは、対象コマンドの直前に置き、空行で区切る。複数の独立したコマンドをワンライナーや `&&` で連結せず、失敗箇所と実行範囲が分かる形で示す。
- 初出の専門用語や略語は、読者が操作を選べるだけの短い説明を添える。説明の重複や対象外の注意書きは増やさない。

## GitHub Issue/PR ラベル運用
- 対象アプリが明確な Issue/PR には、種別・優先度ラベルとは別に `app: <slug>` 形式のアプリラベルを付ける。
- アプリラベルは、主な変更対象となる Django アプリ、共通ライブラリ、または機能領域を示す。複数領域に同程度の変更が入る場合だけ複数のアプリラベルを付ける。
- 横断的な設定、デプロイ、CI、ドキュメント、リポジトリ運用だけの Issue/PR には、無理にアプリラベルを付けない。
- ラベル名は GitHub 上に存在するものを優先し、新規作成が必要な場合は既存の `app: ...` 命名に合わせる。
- `app:` ラベルが存在していても、Issue への紐づきが 0 件のものは対応表へ常設しない。必要になった時点で対応表へ追加する。
- app ラベルを判断するときだけ、`.codex/rules/references/app-labels.md` の対応表を読む。

## バッチ/管理コマンド命名
- Django 管理コマンド、cron、seed、fixture、初期データ投入を作成・変更するときだけ、`.codex/rules/references/management-commands.md` を読む。

## 設計方針
- 基本的に DDD（ドメイン駆動設計）のエッセンスに沿って設計・実装する。
- 各Djangoアプリの `domain/` 配下は基本的に `valueobject/`、`service/`、`repository/` の3領域で構成する。
- 業務ルールや判断ロジックは、可能な限り `domain/` 配下の Value Object、Service、Repository に集約する。
- Django の `views.py`、`forms.py`、`models.py` はフレームワーク連携や入出力、永続化の責務を中心にし、業務ロジックを過度に持たせない。
- Repository は永続化の詳細を隠蔽し、Service が Django モデルのクエリ操作に直接依存しないようにする。
- 外部APIや外部ファイルなどの入力元を抽象化する必要がある場合だけ、`domain/dataprovider/` など責務が明確な領域を追加する。
- UseCase、Factory など追加の DDD 構造は、必要性が明確な場合にだけ作る。
- 基本の3層で十分な場合は追加の層を作らず、過剰品質を避ける。
- 写真GPSから圃場を自動特定する画面は、撮影地点と対応圃場が近距離にある想定で設計する。サンプル・テストデータはこの前提に合わせ、近距離のルートを確認できる座標を設定する。遠距離になる最寄り候補を正常な例として扱わない。

## UI/CSS 方針
- 画面実装は基本的に Bootstrap の既存コンポーネント、ユーティリティクラス、グリッドをベースにする。
- 独自 CSS は、Bootstrap だけでは表現しにくい情報設計、状態表現、細かなレイアウト調整に限定し、最小限にする。
- CSS を使わないという意味ではない。まず Bootstrap で作り、必要な差分だけをアプリ固有 CSS に書く。
- 入力項目や選択肢の直後に操作ボタンを置く場合は、同じ選択肢の一部に見えないよう適度な余白を設ける。Bootstrap の spacing utility を使い、ラジオボタン一覧の後は `mt-3` 程度を目安にする。
- 表示件数や絞り込みなど一覧単位の補助操作は、対象の一覧見出し付近にまとめ、特別な理由がなければ右寄せにする。Bootstrap の flex utility など既存のレイアウト機能を使う。

## UI 権限制御方針
- 管理者専用機能の導線は対象アプリのトップ画面や主要な一覧画面に置き、利用者が管理画面のURLを直接入力することを前提にしない。
- 「スーパーユーザーのみ」「管理者のみ」など、特定権限だけが実行できる操作を画面に置く場合、権限のないユーザーに対してボタンや導線を消さない。
- 未ログインを含む権限のないユーザーには、原則として同じ位置に disabled 状態のボタンを表示し、機能の存在と実行不可であることを分かるようにする。
- disabled 状態の権限制御ボタンには、なぜクリックできないのか、どうすれば使えるようになるのかを近くに表示する。例: 「管理者権限が必要なボタンは無効化されています」「管理者権限が必要なため、データ取得ボタンは無効化されています」。
- ただし、秘匿すべき管理機能、セキュリティ上存在を見せるべきでない操作、またはユーザー体験として明確に不要な導線は例外とし、その理由を実装またはPR説明に残す。

## 外部データ表示の透明性
- e-Stat、EDINET、Yahoo API、官公庁統計、CSV取り込みなど、外部データを画面・レポート・ダッシュボードに表示するときだけ、`.codex/rules/references/external-data-display.md` を読む。

## ユーザー管理の設計パターンの統一
- すべてのアプリにおいて、認証（ID/Pass）は Django 標準の `auth.User` を使用し、アプリ固有の属性やロール（役割）の管理は、各アプリ内で `User` と 1:1 で紐づく `UserAttribute` モデル（またはそれに相当するプロフィールモデル）を定義して行う。
- 同一の `User` に対し、アプリごとに異なる役割（例：`hospital` では医師/患者、`shopping` ではスタッフ/購入者）を独立して定義できる構成を維持すること。
- これにより、システム全体の認証基盤を共通化しつつ、各ドメインに特化した柔軟なユーザー属性管理を実現する。

