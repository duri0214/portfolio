# Portfolio

Django（Python）を用いた、データ分析・可視化ツールのポートフォリオです。

![Python 3.12](https://img.shields.io/badge/python-3.12-green)
![Django 6.0](https://img.shields.io/badge/django-6.0-green)
![MySQL 8.4](https://img.shields.io/badge/mysql-8.4-green)

## 1. 依存ライブラリの追加・同期

実行時に使うライブラリを追加するときは `uv add <パッケージ名>`、開発用ツールを追加するときは `uv add --dev <パッケージ名>` を使います。`uv` は `pyproject.toml` と `uv.lock` を更新するので、両方をコミットしてください。

リポジトリ取得後や依存ライブラリを変更した後は、リポジトリのルートで同期と設定確認を実行します。Python 3.12 と [uv](https://docs.astral.sh/uv/getting-started/installation/) を使用してください。

```bash
uv sync --locked
uv run --locked python manage.py check
```

`pyproject.toml` には直接使うライブラリを記録し、`uv.lock` には間接的に必要なものも含めたバージョンを固定します。Windows と Linux では同じロックファイルを使い、仮想環境は各 OS で作成します。

## 2. 本番サーバー運用

Ubuntu + Apache での設定と更新手順です。

**事前チェック:**

* 利用する機能の `.env.example` を参考に、対応する `.env` を作成済みであること
* Python 3.12、[uv](https://docs.astral.sh/uv/getting-started/installation/)、`libmysqlclient-dev`、`pkg-config`、`python3.12-dev` が利用できること
* Apache の mod_wsgi 設定 `WSGIDaemonProcess` で `python-home` に `/var/www/html/portfolio/.venv` を指定し、Python 3.12 を使うこと

### .env 運用ルール

設定例ファイルは用途別に置いています。利用する機能の `.env.example` を確認し、同じディレクトリに `.env` を作成してください。

#### 1. 設定ファイルの場所

- ルート `.env.example`: Django と各アプリの共通設定・外部APIキー。
- `lib/jira/.env.example`: Jira連携の認証情報。
- `lib/llm/.env.example`: OpenAI/Geminiのキーと環境に合わせた `CHROMA_DB_PATH`。
- `lib/slack/.env.example`: Slack通知用Webhook URL。

#### 2. 本番用の値

- ルート `.env` の `DJANGO_DEBUG_MODE` を `False` に設定します。開発用 `.env` を本番サーバーへそのまま転送しないでください。

### 権限構成

- `ubuntu`: Git操作、`collectstatic` 実行（ソースコード管理・静的ファイル生成）
- `www-data`: Webサーバ実行ユーザー（`media/`, `media/logs/` への書き込み権限が必要）

### 初期構築・venv から uv への移行

初期構築と venv から uv への移行手順は [別ドキュメント](docs/ubuntu_initial_setup.md) にまとめています。

- 初期構築: uv と Python の準備、コード取得、権限設定、初期データ投入。
- venv から uv への移行: 仮想環境の退避、依存同期、失敗時の復旧。

### 通常更新

日常更新では Apache や cron を止めません。最初に作業ツリーに変更がないことを確認します。

```bash
cd /var/www/html/portfolio
git status --short
```

`git status --short` に出力があれば、変更をコミットするか退避してから確認し直してください。出力がなければコードを取り込みます。どのコマンドでも失敗したら、その時点で止めて原因を解消してください。

```bash
cd /var/www/html/portfolio
git pull --ff-only origin master
uv sync --locked --no-dev --python /usr/bin/python3.12
uv run --locked --no-sync python manage.py check

# マイグレーションがデータベースへ加える変更を確認
uv run --locked --no-sync python manage.py migrate --plan
```

Django のマイグレーションはデータベースのテーブル構造やデータを変更します。`migrate --plan` に適用予定が表示された場合は、データベースをバックアップし、バックアップから戻す手順を確認してから次のコマンドを実行します。適用予定がなければ、次のコマンドは何も変更せずに終了します。

```bash
cd /var/www/html/portfolio

# 表示された未適用マイグレーションをデータベースへ適用
uv run --locked --no-sync python manage.py migrate
```

CSS・画像などの静的ファイルを変更した場合は、Apache を再読み込みする前に次を実行します。

```bash
cd /var/www/html/portfolio

# 変更した静的ファイルを公開用ディレクトリへコピー
uv run --locked --no-sync python manage.py collectstatic --noinput
```

更新の最後に Apache を再読み込みします。静的ファイルを変更した場合は、`collectstatic` の後に実行してください。

```bash
sudo systemctl reload apache2
```

期限切れのデータベースセッションを手動で削除する場合は、次を実行します。

```bash
cd /var/www/html/portfolio

# 有効期限を過ぎたDjangoセッションを削除
uv run --locked --no-sync python manage.py clearsessions
```

### Bookman を同じサーバーで動かす場合

Bookman は `bookman_backend` と `bookman_nextjs` の2つのリポジトリで構成されています。
portfolio と同じサーバーで動かす場合も、portfolio の更新には上記の日常更新手順を使います。
`bookman_nextjs` の初期構築は同リポジトリの README を参照してください。ここでは本番更新と、初期データを入れ直す場合の手順を示します。
各コマンドを順に実行し、失敗したらそこで止めて原因を解消してください。

```bash
cd /var/www/html/bookman_backend
git status --short
```

`git status --short` に出力があれば、変更をコミットするか退避してから確認し直してください。出力がなければバックエンドのコードを更新します。

```bash
cd /var/www/html/bookman_backend
git pull --ff-only
source .venv/bin/activate
python manage.py check

# データベースへ加える変更を確認
python manage.py migrate --plan
```

マイグレーションが表示された場合は、Bookman のデータベースをバックアップし、バックアップから戻す手順を確認してから適用します。マイグレーションがなければ、次のコマンドは何も変更せずに終了します。

```bash
cd /var/www/html/bookman_backend
source .venv/bin/activate

# 表示されたマイグレーションを適用
python manage.py migrate
```

バックエンドのコードを更新した後、Apache を再読み込みして Django アプリを読み直します。

```bash
sudo systemctl reload apache2
```

既存データを削除して初期データを入れ直す場合だけ実行します。最初に接続先のデータベース名を表示し、Bookman 用データベースであることを確認してください。

```bash
cd /var/www/html/bookman_backend
source .venv/bin/activate

# 接続先データベース名を表示
python manage.py shell -c "from django.conf import settings; print(settings.DATABASES['default']['NAME'])"
```

接続先が Bookman 用データベースであり、そのデータを削除してよい場合だけ次を実行します。

```bash
cd /var/www/html/bookman_backend
source .venv/bin/activate

# Bookman 用データベースの全データを削除
python manage.py flush --noinput
```

Bookman の初期データに含まれる Django fixture を投入する場合は、次を実行します。このスクリプトは fixture の投入だけを行います。

```bash
cd /var/www/html/bookman_backend
source .venv/bin/activate

chmod +x scripts/import_data.sh
./scripts/import_data.sh
```

```bash
cd /var/www/html/bookman_nextjs
git status --short
```

`git status --short` に出力があれば、変更をコミットするか退避してから確認し直してください。出力がなければフロントエンドのコードを更新します。

```bash
cd /var/www/html/bookman_nextjs
git pull --ff-only
npm ci
npm run build
```

ビルドが成功したら、Bookman の Next.js サービスを再起動し、稼働状態を確認します。

```bash
sudo systemctl restart bookman-nextjs
sudo systemctl status bookman-nextjs --no-pager
```

## 3. アプリケーションの説明

アプリごとの機能、ドメイン、管理コマンドは各 README を参照してください。

| アプリ | 説明 |
| --- | --- |
| ai_agent | [README](ai_agent/README.md) |
| bank | [README](bank/README.md) |
| gmarker | [README](gmarker/README.md) |
| hospital | [README](hospital/README.md) |
| jp_stocks | [README](jp_stocks/README.md) |
| kokkai | [README](kokkai/README.md) |
| linebot_engine | [README](linebot_engine/README.md) |
| shopping | [README](shopping/README.md) |
| soil_analysis | [README](soil_analysis/README.md) |
| taxonomy | [README](taxonomy/README.md) |
| usa_research | [README](usa_research/README.md) |
| vietnam_research | [README](vietnam_research/README.md) |

## 開発メモ

- **CSV から fixture への変換:** `uv run --locked python manage.py convert_csv_to_fixture` を実行します。CSV ファイルは `vietnam_research/management/commands/` に置き、ファイル名を `アプリ名_モデル名.csv` にします（例: `hospital_cityGroup.csv`）。
- **GMarker の API キー制限:** `GOOGLE_MAPS_BE_API_KEY` には、接続元として許可する開発マシンのグローバル IPv6 アドレスを登録します。

### 画面テスト

開発環境では次のコマンドで画面テストを準備し、実行します。

```bash
uv sync --locked
uv run --locked playwright install chromium
uv run --locked pytest -c e2e/pytest.ini e2e --nomigrations
```

画面テストは専用のテスト設定とメモリ上の SQLite データベースを使うため、開発用データベースを変更しません。MySQL 固有のマイグレーションは使わず、モデル定義からテーブルを作成します。通常の Django テストは引き続き MySQL とマイグレーションを検証します。

画面テスト中、ブラウザーから外部サイトへの通信は遮断します。本番サーバーには開発用ライブラリや Chromium を導入しません。

テストでは HTTP 応答、リダイレクト、HTML、画面表示を確認します。失敗時は `test-results/` にトレースとスクリーンショットを保存します。

画面表示の確認では Bootstrap 5.3.0 の固定コピーを使います。CI は HOME アプリの画面画像を基準に比較します。画像比較の条件と未検証範囲は [e2e/README.md](e2e/README.md) を参照してください。

画面テストでは外部フォントとアイコンへの通信を遮断するため、本番と同じ描画結果にはなりません。ローカル Windows では実行に約1分20秒かかります。

アプリ単位の実行例: `uv run --locked pytest -c e2e/pytest.ini e2e/test_taxonomy.py --nomigrations`
