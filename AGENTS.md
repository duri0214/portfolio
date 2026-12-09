# Codex Project Instructions

このリポジトリで作業するときは、作業内容に関係する `.codex/rules/` と `.codex/skills/` を確認する。

## Rules

- 常時適用する運用ルールは `.codex/rules/` に配置する。
- Python・Django・テストなど、作業内容に関係するルールを着手前に確認する。
- `master` へ直接コミットせず、Issue に対応するトピックブランチで作業する。
- 新規またはまっさらなスレッドにこのリポジトリの GitHub Issue URL が貼られた場合は、その Issue を対応対象として扱い、追加確認なしで内容確認、ブランチ作成、Project item の `Status` と、利用可能な場合のネイティブ Issue status を `In progress` に更新、作業着手まで進める。
- コード、ルール、ドキュメントを変更する依頼では、確認後に commit、push、PR作成または更新まで進める。ユーザーが `commit不要`、`push不要`、`PR不要`、`まだコミットしない` と明示した場合だけ停止する。
- 説明、調査、レビュー結果の報告、状態確認だけを求められた場合は、変更や commit、push、PR作成を行わない。
- 説明や処理を追加・変更するときは、MECE（漏れなく重複なく）を意識して整理する。
- 新しい Django アプリを作るときは、アプリ本体の実装と併せて `home` のカタログ項目、紹介ページ、紹介画像、アプリへの導線を用意する。紹介内容は実際のアプリの機能と一致させる。
- `home` はアプリの紹介とカタログを担当する。アプリの画面・URL・View・ドメイン処理・アプリ用テンプレート・動作用の静的ファイルは、リポジトリ直下のアプリ自身に配置する。アプリ固有のために `home` の共通ベースを変更しない。

## Skills

- Codex 用スキルは `.codex/skills/<skill-name>/SKILL.md` に配置する。
- スキル名とフォルダ名は小文字・数字・ハイフンを使う。
- ユーザー依頼がスキルの `description` に該当する場合は、該当 `SKILL.md` を読んでから作業する。
- 個別手順として残すスキルは `ticket`、`review`、`cleanup-branch` とする。

## Classification

- rules と skills は役割で分ける。同じ対象に関する項目でも、常時適用の制約は rules、特定依頼で起動する手順は skills に置く。
- rules/skills を整備する場合は、今回変更する各ファイルの役割が重複していないか確認する。通常のソースコード変更全体にはこの観点を広げない。
- `references/` は分岐別の補助資料や追加資料が必要な場合だけ使い、本文の単純な退避先として使わない。
- Rules: `centos-to-ubuntu-setup`, `django`, `portfolio`, `principles`, `python`, `testing`
- Skills: `cleanup-branch`, `review`, `ticket`

## 常用フロー

### 開発DBを初期Seeder状態へ戻す

1. `python manage.py shell -c "from django.conf import settings; print(settings.DATABASES['default']['NAME'])"` で対象DBを確認する。
2. `python manage.py flush --noinput` を実行する。これは全アプリのデータを削除する。
3. Windowsでは `.\scripts\step2_import_data.ps1`、Linuxでは `./scripts/step2_import_data.sh` を実行して初期Seederを投入する。
4. アプリ単位のテーブル削除や個別fixtureの投入は、標準のリセット手順に含めない。

### ブランチ作成

1. 作業開始前に対応する GitHub Issue を用意する。新規スレッドに Issue URL が貼られている場合は、その Issue を使い、追加確認なしで着手する。Issue がなければ `ticket` スキルで作成する。
2. `git status --short --branch` で現在のブランチと変更を確認する。
3. 未コミット変更がある場合は `git stash push -u -m "branch:<Issue番号>"` で退避する。既存作業を壊す可能性がある変更は、復元先を判断するまで stash に残す。
4. `gh repo view --json defaultBranchRef --jq .defaultBranchRef.name` で既定ブランチを確認し、`git fetch origin --prune` で最新化する。
5. 既定ブランチを起点に、`<Issue番号>-<英小文字と数字の短い説明>` 形式のトピックブランチを作成する。例: `955-integrate-codex-hotl`。
6. Issue の assignee、Project、Project item の `Status`、ネイティブ Issue status を確認する。通常の遷移は、起票時 `Todo`、着手時 `In progress`、レビュー開始時 `In review`、完了時 `Done` とする。Issue と Project item は別々に記録されるため、利用可能な場合は両方を同じ段階に更新する。Project item は `gh project item-edit <Project番号> --owner <owner> --url <Issue URL> --field Status --value "In progress"`、ネイティブ status は `gh api repos/<owner>/<repo>/issues/<Issue番号> --method PATCH -f status="In progress"` のように更新する。利用可能な Issue status は `gh api repos/<owner>/<repo>/planning-statuses` で確認する。planning-statuses が `404` の場合はネイティブ status を更新せず、Project Status を使う。それ以外の失敗は原因を調べる。`gh issue view --json status` が使えない場合は `gh api repos/<owner>/<repo>/issues/<Issue番号> --jq '{state,state_reason,status}'` でネイティブ status を読み、`gh issue view <Issue番号> --json assignees,projectItems` で Project item の値を再確認する。
7. 子Issueの状態を変えても、親Issueの status は自動で変更しない。親Issueも着手する場合は、そのIssue自体を `In progress` にする。Issue を再オープンした場合は `Todo` に戻す。Project item がアーカイブ済みなら、作業対象として表示する必要があることを確認してから復元・更新する。アーカイブ済み item はそのまま編集できない。変更後、対象Issueの Project item とネイティブ status をそれぞれ再確認する。

### コミットと push

1. `master` / `main` 上ではコミットしない。Issue 番号付きのトピックブランチを使う。
2. `AGENTS.md` と変更に関係する `.codex/rules/` を確認する。
3. Python変更では、対象ファイルに `black` を実行し、変更範囲に応じたDjangoテストを実行する。ルール・ドキュメントだけの変更では `git diff --check` を実行する。
4. `git diff --stat`、`git diff --check`、`git diff` でIssueに関係する差分だけであることを確認する。
5. 問題がなければ、内容が分かる短いメッセージでコミットし、push する。変更依頼では、明示的な停止指定がない限り確認待ちで止めない。
6. `git commit --amend`、`git push --force`、`git push --force-with-lease` は、明示的な許可なしに使わない。

### PR作成と更新

1. `master` / `main` 上ではPRを作成しない。baseブランチは `gh repo view --json defaultBranchRef --jq .defaultBranchRef.name` で確認する。
2. ブランチ名の先頭の数字をIssue番号として扱い、Issueのタイトル、本文、ラベル、assignee、Projectを確認する。
3. `git diff --stat origin/<base>..HEAD`、`git diff --name-status origin/<base>..HEAD` でPRの差分を確認する。
4. PR本文は日本語で、概要、主な変更点、目検手順、自動テストの範囲、`Closes #<Issue番号>` を含める。
5. 機械的に判定できる動作、状態遷移、制約、エラー、URL到達性は、できるだけ自動テストで確認する。目検手順は、自動化で代替できず、かつ人の判断が重要な表示品質・操作感・実機差などに限る。目検項目を残す場合は、自動化できない理由と人が確認すべき期待結果を明記し、項目数を必要最小限にする。ユーザーが提示した画面や操作結果で期待値を確認できた項目は、確認した証跡と範囲をPR本文に記して `[x]` に更新する。未確認の操作や期待値が同じ項目に含まれる場合はチェック欄を分割し、未確認分を `[ ]` に残す。実行・確認していない項目を `[x]` にしない。
6. 現在のブランチにPRがなければ `gh pr create --base <base> --head <current-branch> --title "#<Issue番号> <Issueタイトル>" --body-file <body-file>` で作成する。既存PRがあれば `gh pr edit <番号> --body-file <body-file>` で更新する。
7. 作成・更新後に `gh issue view <Issue番号> --json assignees,labels,projectItems` と `gh pr view <PR番号> --json url,assignees,labels,projectItems` を実行し、IssueとPRのassignee、ラベル、Project名、Project item の `Status` を照合する。PR側に不足があれば `gh pr edit <PR番号> --add-assignee <login> --add-label <ラベル名> --add-project <Project名>` などで補う。レビュー可能なPRを作成したら、IssueとPRのProject item を `In review` にする。PR の Project item はリンク先 Issue と同じ作業段階に揃える。マージ後は Issue を `Done` とし、Issue の `state` / `state_reason` / ネイティブ status と Project item `Status`、PRのProject itemを再取得して反映を確認する。Issue を再オープンした場合は Issue と Project item を `Todo` に戻す。失敗した項目は原因と現在の値を報告する。変更依頼では、明示的な `PR不要` 指定がない限り作成または更新まで進める。

git や gh の操作が失敗した場合は、API で迂回せず原因を切り分けて報告する。Project操作の権限が不足する場合は、`gh auth refresh -s read:project -s project` が必要であることを伝える。
