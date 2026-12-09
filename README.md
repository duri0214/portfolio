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

## 2. 本番サーバ メンテナンス手順

サーバ（Ubuntu + Apache）でのデプロイ・更新手順です。

**事前チェック:**

* `.env` が作成済みであること（各アプリの `.env.example` を参考に作成）
* Python 3.12、[uv](https://docs.astral.sh/uv/getting-started/installation/)、`libmysqlclient-dev`、`pkg-config`、`python3.12-dev` が利用できること
* Apache の `WSGIDaemonProcess` が `/var/www/html/portfolio/.venv` を参照し、mod_wsgi と同じ Python 3.12 を使用していること
* 切り替え中は portfolio の cron ジョブも停止し、DB と現在のソースのリビジョンをバックアップしておくこと

### .env 運用ルール

#### 1. .env の役割整理

* **.env.example** (ルート)
    * Django本体や外部API（Google Maps, LINE, Stripe等）のキー定義。
* **lib/jira/.env.example**
    * Jira連携用の認証情報定義。
* **lib/llm/.env.example**
    * OpenAI/Gemini APIキー。
    * **CHROMA_DB_PATH**: ベクトルDBの保存先。
        * **注意事項**: 環境ごとに設定変更が必要です。本番（Linux）に Windows パス（`C:\...`）を持ち込まないよう、相対パス（
          `./chroma_db`）の使用を推奨します。パス設定は環境の責務であり、不整合を防ぐため各環境で適切に設定してください。
* **lib/slack/.env.example**
    * Slack通知用のWebhook URL等。

#### 2. 本番用のデバッグ設定確認

FTP/SFTP でローカル開発用のルート `.env` を本番サーバーへ転送した場合は、Apache を再起動する前に本番用の値へ変更してください。ローカル用の `.env` をそのまま転送しない運用を推奨します。

```dotenv
DJANGO_DEBUG_MODE=False
```

`DJANGO_DEBUG_MODE=True` のままでは、Django のデバッグモードが有効になります。Apacheアクセスダッシュボードを含む本番機能を意図した設定で動かすため、必ず `False` を設定してください。

既存の `DJANGO_DEBUG_MODE` を本番用の値へ更新するには、サーバー上で次を実行します。

```bash
cd /var/www/html/portfolio
sed -i -E 's/^DJANGO_DEBUG_MODE=.*/DJANGO_DEBUG_MODE=False/' .env
```

### 権限構成

- `ubuntu`: Git操作、`collectstatic` 実行（ソースコード管理・静的ファイル生成）
- `www-data`: Webサーバ実行ユーザー（`media/`, `media/logs/` への書き込み権限が必要）

### 初回構築・初回移行（必要な場合のみ）

初回構築、uv への初回移行、Apache・cron を停止するメンテナンスの手順は [別ドキュメント](docs/ubuntu_initial_setup.md) にまとめています。日常更新ではApacheやcronを止めず、復旧用のHEAD記録も不要です。普段の更新はこの下の「通常更新」だけを使います。

### 通常更新

日常更新では Apache や cron を止めません。作業ツリーが clean であることを確認し、pull、依存同期、必要な migration、Apache の reload を行います。コマンドが失敗したらそこで止めてください。

```bash
cd /var/www/html/portfolio
git status --short
git pull --ff-only origin master
uv sync --locked --no-dev --python /usr/bin/python3.12
uv run --locked --no-sync python manage.py check
uv run --locked --no-sync python manage.py migrate
sudo systemctl reload apache2
```

`git status --short` に変更が表示されたら、破棄せず内容を確認してから続けてください。migration が含まれる更新では、適用前に変更範囲を復元できる DB バックアップと復元方法を確認します。migration がなければ `migrate` は何も変更しません。

静的ファイルを変更した場合だけ、Apache の reload 前に実行します。

```bash
uv run --locked --no-sync python manage.py collectstatic --noinput
```

DB のバックアップが必要な更新では、変更範囲を復元できる方法で事前に取得してください。初回移行用の `.venv` 退避、権限設定、cron の一時停止・退避、復旧用の HEAD 記録は通常更新では行いません。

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

# データを入れ直す場合だけ実行する
python manage.py flush --noinput
chmod +x scripts/import_data.sh
./scripts/import_data.sh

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
