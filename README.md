# Portfolio

Django(Python)を用いた、各種データ分析・可視化ツールのポートフォリオです。

![Python 3.12](https://img.shields.io/badge/python-3.12-green)
![Django 6.0](https://img.shields.io/badge/django-6.0-green)
![MySQL 8.4](https://img.shields.io/badge/mysql-8.4-green)

## 1. セットアップ

### uv による環境構築

Python 3.12 と [uv](https://docs.astral.sh/uv/getting-started/installation/) を用意し、リポジトリのルートで実行します。uv が `.venv` を作成します。

```bash
uv sync --locked
uv run --locked python manage.py check
```

`pyproject.toml` は直接利用する依存の台帳、`uv.lock` は推移的依存を含む解決結果です。依存の追加は `uv add <パッケージ名>`、開発用は `uv add --dev <パッケージ名>` を使い、両ファイルをコミットします。Windows と Linux では同じロックファイルを使い、仮想環境は各 OS で作成します。

## 2. 本番サーバー運用

Ubuntu + Apache での設定と更新手順です。

**事前チェック:**

* `.env` が作成済みであること（各アプリの `.env.example` を参考に作成）
* Python 3.12、[uv](https://docs.astral.sh/uv/getting-started/installation/)、`libmysqlclient-dev`、`pkg-config`、`python3.12-dev` が利用できること
* Apache の `WSGIDaemonProcess` が `/var/www/html/portfolio/.venv` を参照し、mod_wsgi と同じ Python 3.12 を使用していること

### .env 運用ルール

設定例は用途別に分けています。各 `.env.example` を見て、対応する `.env` に必要な値を設定してください。

#### 1. 設定ファイルの場所

- ルート `.env.example`: Django と各アプリの共通設定・外部APIキー。
- `lib/jira/.env.example`: Jira連携の認証情報。
- `lib/llm/.env.example`: OpenAI/Geminiのキーと環境に合わせた `CHROMA_DB_PATH`。
- `lib/slack/.env.example`: Slack通知用Webhook URL。

#### 2. 本番用の値

- ルート `.env` の `DJANGO_DEBUG_MODE=False` を確認し、開発用 `.env` をそのまま転送しない。

### 権限構成

- `ubuntu`: Git操作、`collectstatic` 実行（ソースコード管理・静的ファイル生成）
- `www-data`: Webサーバ実行ユーザー（`media/`, `media/logs/` への書き込み権限が必要）

### portfolio の初期構築・venv から uv への移行

portfolio の初期構築と venv から uv への移行手順は[別ドキュメント](docs/ubuntu_initial_setup.md)にまとめています。内容は次の通りです。

- uv と Python の準備、コード取得、権限設定、初期データ投入。
- venv から uv へ移行する場合の仮想環境退避、依存同期、失敗時の復旧。

### 通常更新

日常更新では Apache や cron を止めません。作業ツリーに変更がないことを確認してから、コードの取得と依存ライブラリの同期を行います。未適用の DB マイグレーションを適用し、Apache を reload します。コマンドが失敗したらそこで止めてください。

```bash
cd /var/www/html/portfolio
git status --short
git pull --ff-only origin master
uv sync --locked --no-dev --python /usr/bin/python3.12
uv run --locked --no-sync python manage.py check

# 未適用のデータベースマイグレーションを適用（未適用がなければ何もしない）
uv run --locked --no-sync python manage.py migrate
```

CSS・画像など静的ファイルを変更した場合は、Apache を reload する前に次を実行します。

```bash
cd /var/www/html/portfolio

# 変更した静的ファイルを公開用ディレクトリへコピー
uv run --locked --no-sync python manage.py collectstatic --noinput
```

更新の最後に Apache を reload します。静的ファイルを変更した場合は、`collectstatic` の後に実行してください。

```bash
sudo systemctl reload apache2
```

`clearsessions` は期限切れセッションを削除します。期限切れセッションを整理するときに実行します。

```bash
uv run --locked --no-sync python manage.py clearsessions
```

`git status --short` に変更が表示された場合は pull せず、変更をコミットするか退避してください。作業ツリーに変更がない状態にしてから更新を再開します。未適用の DB マイグレーションがある場合は、適用前に DB をバックアップし、そのバックアップから復元できることを確認します。

#### 8. Bookman を同じサーバーで動かしている場合

Bookman は `bookman_backend` と `bookman_nextjs` の 2 リポジトリで構成されています。
portfolio と同じサーバーに配置しますが、portfolio 自身の更新は上記の日常更新手順で行います。
frontend の初回セットアップは `bookman_nextjs` の README を参照し、ここでは本番更新手順だけを示します。

```bash
cd /var/www/html/bookman_backend
git fetch --prune origin
git pull
source .venv/bin/activate
python manage.py check
python manage.py migrate
```

既存データを削除して初期データを入れ直す場合だけ、次を実行します。

```bash
cd /var/www/html/bookman_backend
source .venv/bin/activate

# 対象DBを確認し、既存データを削除してよい場合だけ実行

python manage.py flush --noinput
```

Bookman の初期データを投入する場合は、次を実行します。

```bash
cd /var/www/html/bookman_backend

chmod +x scripts/import_data.sh
./scripts/import_data.sh
```

```bash
cd /var/www/html/bookman_nextjs
git fetch --prune origin
git pull
npm ci
npm run build
sudo systemctl restart bookman-nextjs
sudo systemctl status bookman-nextjs --no-pager

sudo systemctl restart apache2
```

`flush --noinput` は既存データを削除するため、対象 DB を確認したうえでデータを入れ直す場合だけ実行します。`scripts/import_data.sh` は fixture 投入だけを行います。

## 3. アプリケーションの説明

アプリごとの機能、ドメイン、管理コマンドは各 README を参照してください。

| アプリ | 説明 |
| --- | --- |
| vietnam_research | [README](vietnam_research/README.md) |
| usa_research | [README](usa_research/README.md) |
| soil_analysis | [README](soil_analysis/README.md) |
| linebot_engine | [README](linebot_engine/README.md) |
| hospital | [README](hospital/README.md) |
| bank | [README](bank/README.md) |
| shopping | [README](shopping/README.md) |
| jp_stocks | [README](jp_stocks/README.md) |

## 開発メモ

- **CSVからFixtureへの変換:** `uv run --locked python manage.py convert_csv_to_fixture` を実行。
    - CSVファイルを `vietnam_research/management/commands/` 配下に配置します。
    - ファイル名は `アプリ名_モデル名.csv`（例: `hospital_cityGroup.csv`）とする必要があります。
- **GMarker IP制限:** `GOOGLE_MAPS_BE_API_KEY` の制限には、開発マシンのグローバルIPv6アドレス（例: `2001:db8::1`）を設定すること。

### 画面テスト

開発環境では `uv sync --locked` で開発用依存を導入し、`uv run --locked playwright install chromium` で Chromium を準備します。`uv run --locked pytest -c e2e/pytest.ini e2e --nomigrations` で実行します。専用のメモリ内 SQLite DB とテスト用設定を使い、開発 DB を変更しません。MySQL 固有のマイグレーションを避けるためモデルからテーブルを作成します。通常の Django テストは引き続き MySQL とマイグレーションを検証します。ブラウザから外部への通信は遮断します。本番サーバーでは開発用依存とブラウザを導入しません。
画面テストは HTTP 応答、リダイレクト、HTML と表示内容を確認し、失敗時は `test-results/` にトレースやスクリーンショットを保存します。画面確認では Bootstrap 5.3.0 をテスト用の固定コピーから読み込みます。CI では HOME の画像を基準と比較します。外部フォントやアイコンを遮断しているため、本番の完全な描画再現ではありません。画像比較の条件と未検証範囲は [e2e/README.md](e2e/README.md) を参照してください。ローカル Windows の画面テストは約1分20秒です。

アプリ単位の実行例: `uv run --locked pytest -c e2e/pytest.ini e2e/test_taxonomy.py --nomigrations`
