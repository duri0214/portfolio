---
name: ticket
description: GitHub Issue を日本語で整理・作成する。「issue書いて」「チケット作って」「リファクタリングチケット作って」「ticket作って」など、開発着手前の課題整理や GitHub Issue 作成の依頼で使用する。
---

# チケット・Issue 作成規約

- **出力言語は必ず日本語とすること。**
- 会話の流れと調査結果から、GitHub Issue に起票できる作業内容を整理する。
- ユーザーから「issue書いて」「チケット作って」などの依頼があった場合は、`gh issue create` で GitHub Issue を作成する。
- ユーザーから明示的に「本文だけ」「下書きだけ」と依頼された場合のみ、Markdown のコードブロック（生md）で Issue 本文を生成する。
- Issue 作成依頼は作成許可として扱い、作成内容とメタ情報を一意に判断できる場合は追加確認なしで `gh issue create` まで実行する。
- 親チケットは、今回の依頼と関連する現在ブランチの Issue、open PR、または会話で明示された open Issue から推定する。作業中ブランチや open Issue が今回の依頼と無関係なら親にしない。親候補の判定と設定方法は「Issue 作成時のメタ情報設定」の **Parent issue** に従う。
- 親チケットとして作成または更新する Issue のタイトルは、先頭に `親チケット｜` を付ける。
- 会話の流れ、現在ブランチ、関連 Issue/PR、変更予定ファイルから対象アプリを推定できる場合は、確認なしで既存の `app: <slug>` ラベルを付ける。推定が外れていた場合はユーザーが後で直せるため、作成後の報告で付けたラベルを明記する。

## Issue 本文の記法

- Issue 本文には GitHub task list 記法（`- [ ]` / `- [x]`）を使わない。完了条件、受け入れ条件、確認範囲は通常の箇条書きで記載する。
- PR 本文の目検手順はこの制約の対象外とし、`AGENTS.md` の規約に従ってチェックボックスを使う。

## Issue 本文の生成フォーマット

```markdown
**タイトル:** [タイトル]

**本文:**
## 概要
[概要]

## 主な対応内容
- 対応内容

## 期待される効果
- 効果
```

## 報告

- Issue 本文だけを生成した場合は、本文だけ生成したことを簡潔に報告する。
- GitHub Issue を作成した場合は、作成した Issue のURLと要約を報告する。
- 親チケットを指定された場合は、親子関係を設定できたか報告する。
- app ラベルを付けた場合は、どのラベルを付けたか報告する。推定できず付けなかった場合も、その旨を短く報告する。
- Issue 作成後にブランチを作る場合は、`AGENTS.md` の常用フローへ引き継ぐ。

## Issue 作成時のメタ情報設定

GitHub Issue を実際に作成する場合は、本文生成に加えて以下をできるだけ設定すること。設定できない項目があっても、Issue 作成自体は止めないこと。

- **Parent issue**: 現在ブランチ名の先頭番号、現在ブランチの open PR、または会話で明示された open Issue を起点 Issue として確認する。起点 Issue に GitHub Sub-issues の親がある場合は、その親を新規 Issue の親として扱い、起点 Issue 自身を親にしない。起点 Issue が open で親を辿れない場合だけ、起点 Issue 自身を新規 Issue の親として扱う。本文上の `親チケット: #<番号>` と GitHub Sub-issues の親が食い違う場合は、GitHub Sub-issues の親を優先する。現在ブランチが `master` / `main` の場合、または現在ブランチに紐づく Issue/PR が closed/merged の場合は、そこから親を引き継がず親なしの新規チケットとして扱う。親候補を一意に決められる場合は追加確認なしで本文に `親チケット: #<番号>` を含め、Issue 作成後に GitHub の Sub-issues 機能で親子関係を設定する。親候補がない場合は親なしで作成する。親候補が複数あり一意に決められない場合だけユーザーに確認する。設定できない場合は、本文上の参照だけは残し、失敗理由を報告する。
- **Parent issue**: 現在ブランチ名の先頭番号、現在ブランチの open PR、または会話で明示された open Issue を起点 Issue として確認する。まず起点が今回の依頼と関連するかを確かめ、無関係なら親候補にしない。関連する起点 Issue に GitHub Sub-issues の親がある場合は、その親を新規 Issue の親として扱い、起点 Issue 自身を親にしない。起点 Issue が open で親を辿れない場合だけ、起点 Issue 自身を新規 Issue の親として扱う。本文上の `親チケット: #<番号>` と GitHub Sub-issues の親が食い違う場合は、GitHub Sub-issues の親を優先する。現在ブランチが `master` / `main` の場合、または現在ブランチに紐づく Issue/PR が closed/merged の場合は、そこから親を引き継がず親なしの新規チケットとして扱う。関連する親候補を一意に決められる場合は追加確認なしで本文に `親チケット: #<番号>` を含め、Issue 作成後に GitHub の Sub-issues 機能で親子関係を設定する。親候補がない場合は親なしで作成する。親候補が複数あり一意に決められない場合だけユーザーに確認する。設定できない場合は、本文上の参照だけは残し、失敗理由を報告する。
- **Assignee**: `gh api user --jq .login` などで自分自身の GitHub ユーザー名を取得し、Issue の assignee に自分自身を設定する。
- **Issue status**: Issue status が利用可能か `gh api repos/<owner>/<repo>/planning-statuses` で確認する。担当者の割り当てによりネイティブ status が自動で `Todo` になる場合があるため、作成後に `gh api repos/<owner>/<repo>/issues/<番号> --jq '{state,state_reason,status}'` で確認する。これは Project item の `Status` とは別に記録する。planning-statuses が `404` の場合はネイティブ status を更新せず、他のエラーは原因を調べる。ネイティブ status の更新が必要な場合は `gh api repos/<owner>/<repo>/issues/<番号> --method PATCH -f status="<status>"` を使い、`gh issue view --json status` が使えない CLI では REST の応答で再確認する。`Done`、`Not planned`、`Duplicate` は Issue を閉じるため、完了理由を確かめて選ぶ。
- **Label**: 依頼内容や対象アプリから適切な label を推測できる場合は確認なしで設定する。`.codex/rules/` または `.codex/skills/` 配下の変更が主目的の場合は、既存の `rules-skills` ラベルを付ける。アプリラベルは `.codex/rules/portfolio.md` の「GitHub Issue/PR ラベル運用」を参照し、既存の `app: <slug>` ラベルを優先する。判断できない場合は省略する。ラベルを付けた場合も省略した場合も、作成後の報告に含める。
- **Projects**: `gh project list --owner duri0214 --format json` などで Project 一覧を取得し、依頼内容に該当する Project を選ぶ。該当 Project が一つだけなら、その `title` を使って Issue に設定する。Project 名を固定文字列で決め打ちしないこと。Project 操作の権限が不足している場合は、`gh auth refresh -s read:project -s project` が必要なことを伝える。Project item の `Status` はネイティブ Issue status と別に確認し、Project の同期設定が不明なら同期していると仮定しない。

## 確認が必要な場合

- Issue の目的、タイトル、本文を会話や調査結果から一意に作れない場合。
- 親候補が複数あり、どれを親にするべきか一意に判断できない場合。
- ユーザーが「本文だけ」「下書きだけ」と明示している場合。
- `gh issue create` やメタ情報設定が失敗し、API 等で迂回せず原因切り分けが必要な場合。
