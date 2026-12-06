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

### uv 初回移行と通常更新

初回移行は以下の準備と移行手順を実施します。通常更新は後述の手順を使用します。いずれも未コミット変更と未追跡ファイルを確認し、本番固有のスクリプトの実行権限や collectstatic の出力を保全してください。

#### uv 移行時の進め方（Issue #343）

Ubuntu に [公式手順](https://docs.astral.sh/uv/getting-started/installation/)で uv をインストールし、シェルを再読み込みして `command -v uv` と `uv --version` を確認します。必要なら `~/.local/bin` を PATH に追加します。`python3.12 --version` と `pkg-config --version` を確認し、必要なパッケージを導入します。

```bash
sudo apt update
sudo apt install python3.12 python3.12-dev libmysqlclient-dev pkg-config
```

PR の Ubuntu CI を確認して master にマージした後、本番サーバーで以下の手順を実行します。ブランチへの切り替えは不要です。Apache と portfolio の cron を停止し、旧環境、切り替え前のコミット、DB のバックアップを確保してから取り込みます。

移行後は Django のチェック、DEBUG 設定、Apache のログと画面、主要バッチを確認してから cron を再開します。問題があればサービスを停止したまま、後述の手順で旧環境と切り替え前のソースに戻し、DB に変更があればバックアップからの復旧を判断します。

#### 1. ソースコードの更新

```bash
sudo systemctl stop apache2
cd /var/www/html/portfolio
git rev-parse HEAD  # 復旧用に記録
git status --short --untracked-files=all
git diff
git pull --ff-only origin master
```

#### 2. サーバーセットアップ (権限設定)

サーバー構築時、または権限エラーが発生した際に実行してください。
これにより、以降に生成されるファイルも自動的に適切な権限（ACL）を継承します。
`.venv` は実行ファイルを含むため、一括 `chmod 664` の対象から除外します。

```bash
sudo chown -R ubuntu:www-data /var/www/html/portfolio
sudo find /var/www/html/portfolio -path /var/www/html/portfolio/.venv -prune -o -type d -exec chmod 775 {} +
sudo find /var/www/html/portfolio -path /var/www/html/portfolio/.venv -prune -o -type f -exec chmod 664 {} +
sudo chmod +x /var/www/html/portfolio/scripts/*.sh
sudo apt update && sudo apt install acl -y
sudo setfacl -R -d -m u:ubuntu:rwx /var/www/html/portfolio/media
sudo setfacl -R -d -m g:www-data:rwx /var/www/html/portfolio/media
sudo setfacl -R -d -m o::rx /var/www/html/portfolio/media
```

#### 3. uv による本番環境の構築

初回移行時のみ、既存の `.venv` をリポジトリ外に退避します。退避先が存在しないことを確認してから実行してください。通常更新では `mv` は実行せず、`uv sync` 以降を実行します。uv も Apache や cron が使う `.venv` を作成するため、既存の参照パスは変わりません。

```bash
cd /var/www/html/portfolio
test ! -e /var/www/html/portfolio-venv-before-uv
mv -T .venv /var/www/html/portfolio-venv-before-uv  # 初回のみ
uv lock --check
uv sync --locked --no-dev --python /usr/bin/python3.12
uv pip check
test ! -e requirements.txt
uv run --locked --no-sync python manage.py check
uv run --locked --no-sync python manage.py shell -c "from django.conf import settings; assert settings.DEBUG is False"
```

コマンドが失敗した場合や DEBUG の確認が失敗した場合は、Apache と cron を再開せず原因を解消します。`--no-sync` は本番用に同期済みの環境をそのまま使い、開発用依存が追加されることを防ぎます。

初回移行を戻す場合は Apache と cron を停止したまま、新しい `.venv` を別名に退避し、`/var/www/html/portfolio-venv-before-uv` を元の `.venv` に戻します。ソースも記録したリビジョンに戻してから起動を確認します。マイグレーション済みの場合、コードや環境を戻すだけでは DB は戻らないため、適用した変更に応じて事前の DB バックアップからの復旧を判断してください。新環境の動作確認後に旧環境を削除できます。

#### 4. Django メンテナンス

移行時に必要な操作だけ実行します。DB の変更前にバックアップを確認してください。

```bash
uv run --locked --no-sync python manage.py collectstatic --noinput
uv run --locked --no-sync python manage.py migrate
uv run --locked --no-sync python manage.py clearsessions

# collectstatic 後の static 出力確認（0 なら static/admin が存在）
test -d static/admin; echo $?
ls -la static | head
```

#### 5. スーパーユーザーの作成

新規構築時のみ実施します。既存データがある移行や通常更新では実施しません。

```bash
uv run --locked --no-sync python manage.py createsuperuser
# ※ ID '1' のユーザーを作成してください
# （vietnam_research 等の一部の fixture が、作成者/管理者として user_id: 1 に依存しています）
```

#### 6. データのインポート手順

新規構築時のみ実施します。既存データがある移行や通常更新では実施しません。

各アプリの Fixture と初期化バッチを、以下の順序で実行してください。
※ 備忘録：配布用 fixture (*/user.json) のパスワード実体は test#1234 です

手動実行の代わりに、以下のスクリプトで一括実行できます。

**Windows (PowerShell)**

```powershell
.\scripts\step2_import_data.ps1
```

**Linux (bash)**

```bash
chmod +x scripts/step2_import_data.sh
uv run --locked --no-sync bash scripts/step2_import_data.sh
```

#### 7. Apache と cron の再開

```bash
sudo systemctl restart apache2
sudo tail -n 50 /var/log/apache2/error.log

# Apache と同じ www-data ユーザーで Django の設定を確認する
sudo -u www-data /var/www/html/portfolio/.venv/bin/python /var/www/html/portfolio/manage.py shell -c "from django.conf import settings; print(settings.DEBUG)"
```

最後の出力が `False` であること、Apache のログと画面にエラーがないことを確認してから、停止した portfolio の cron ジョブを再開します。cron が `.venv/bin/python` を直接呼ぶ設定はそのまま使えます。`True` の場合は、ルート `.env` の `DJANGO_DEBUG_MODE=False` を確認・修正してから Apache を再起動します。

### 通常更新

portfolio の cron ジョブを停止し、設定を記録します。DB を変更する場合はバックアップを取得します。Apache を停止し、未コミット変更と未追跡ファイルを確認して本番固有の変更を保全し、pull を妨げる変更を整理します。

```bash
sudo systemctl stop apache2
cd /var/www/html/portfolio
git status --short --untracked-files=all
git diff
git rev-parse HEAD  # 復旧用に記録
git pull --ff-only origin master
uv lock --check
uv sync --locked --no-dev --python /usr/bin/python3.12
uv pip check
uv run --locked --no-sync python manage.py check
```

更新内容に応じて `uv run --locked --no-sync python manage.py migrate`、`collectstatic --noinput`、`clearsessions` を実行します。Apache を再起動し、上記の状態・ログ・DEBUG の確認と画面・定期バッチの確認後に cron を再開します。失敗時は停止したまま原因を調べ、必要に応じて記録したコミットと DB バックアップから復旧します。

#343 の本番作業では依存同期、Django のシステムチェック、Apache 起動、DEBUG=False、taxonomy トップ画面を確認しました。定期バッチなどその他の操作は各作業時に確認してください。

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

## 3. 各アプリケーションの機能とバッチ

### [vietnam_research] ベトナム株価分析・統計

ベトナムの株価データや統計指標（FAO、経済指標）の可視化を行います。
各期間（14日、7日、3日）を遡り、すべての期間で株価が上昇傾向（回帰直線の傾きが正）であれば `passed` をインクリメントします。
時系列データが存在しない場合は画像が保存されません。

- **主要バッチ:**
    - `daily_import_market_data / sbi / vietkabu`: 各種データインポート
    - `generate_industry_dummy_data`: 分析用ダミーデータ生成
    - `daily_industry_chart_and_uptrend`: 上昇トレンド判定とチャート生成
    - `daily_industry_stacked_bar_chart`: 業種別積上棒グラフ生成
    - `monthly_fao_food_balance_chart`: 水産物供給量グラフ生成
    - `monthly_vietnam_statistics`: ベトナム統計局経済指標の取り込み

### [usa_research] 米国株・マクロ指標分析

米国市場のマクロ指標、セクターローテーション、資産クラスの長期推移を可視化し、広瀬隆雄氏の手法に基づく「決算ウォッチ」機能を備えています。

- **主要バッチ:**
    - `update_macro_indicators`: ISM, US10Y, VIX等の取得
    - `update_sector_rotation`: セクター別騰落率とRS順位の計算
    - `monthly_update_historical_assets`: 資産クラス別（SPY, TLT等）の長期価格推移の取得
    - `daily_update_msci_weights`: MSCI国別ウェイトレポートの要約取得
    - `fetch_usa_rss`: 米国投資関連のRSSフィード取得

### [soil_analysis] 土壌分析・気象予報

気象庁データに基づく予報と、土壌計測データの管理を行います。

- **天気データの扱い:**
    - `weather_fetch_forecast` は JMA API から予報を取得し、`soil_analysis.JmaWeather` に地域・日付ごとの予報レコードとして保存します。
    - `soil_analysis.JmaWeather` は実行時に既存データを削除してから取得結果を保存するため、履歴蓄積ではなく現在取得できる予報の入れ替えとして扱います。
    - `taxonomy` の鶏観察画面は `soil_analysis.JmaWeather` を参照しません。`taxonomy.EggLedger.weather_code` に当時記録した天気コードを保持し、そのコードから天気アイコンを表示します。
    - `taxonomy` 側の天気は観察記録に紐づく過去の記録なので、日次の天気予報更新バッチで動的に更新する対象ではありません。

- **ドメイン知識（圃場ブロック）:**
  圃場は 3x3 の 9ブロックで管理されます。計測器の配置やデータ構造は以下の通りです。
    ```text
    ┌────┬────┬────┐
    │ C3 │ B3 │ A3 │  (Row 3)
    ├────┼────┼────┤
    │ C2 │ B2 │ A2 │  (Row 2)
    ├────┼────┼────┤
    │ C1 │ B1 │ A1 │  (Row 1)
    └────┴────┴────┘
     (Col C) (Col B) (Col A)
    ```
    - 行（Row）: 1, 2, 3 / 列（Col）: A, B, C
    - 物理性（土壌硬度）は各ブロック単位で計測されます。
    - 化学分析は圃場（LandLedger）単位で管理されます。

- **テストデータ生成:**
  ```bash
  # 土壌硬度計測器のダミーCSV生成
  uv run --locked python manage.py hardness_generate_dummy_csv --num_fields 20
  ```

### [linebot_engine] LINE Bot 基盤

メッセージログの蓄積と健康チェック機能を備えたエンジン。

- [qiita記事：LINEからChatGPTと会話し、絵も描く](https://qiita.com/YoshitakaOkada/items/f51f52a8041439a1dbc9)

- **メンテナンス:**
  ```bash
  # 月次ログクリーンアップ
  uv run --locked python manage.py monthly_cleanup_linebot_engine
  ```

### [hospital] 不在者投票管理

病院内での不在者投票事務（名簿作成、選管への請求等）をサポートします。

### [bank] 銀行明細管理

MUFG普通預金のCSV（Eco通帳）アップロードおよび明細の集計・管理を行います。

- **テストデータ生成:**
  ```bash
  # MUFG普通預金のダミーデータ生成
  uv run --locked python manage.py generate_mufg_dummy_data --count 100
  ```

### [shopping] 購入デモ・出店計画

商品購入デモに加えて、店舗候補の座標や e-Stat 人口統計を使った出店計画画面を提供します。
出店計画では、保存済み Google Maps レビューを半径500mの3x3グリッドへ集約して表示します。

- **ドキュメント:**
  - [shopping/README.md](shopping/README.md)

### [jp_stocks] 日本株板シミュレータ

`Order` モデルを用いた板情報の動的計算とマッチングシミュレーション。

## 開発メモ

- **CSVからFixtureへの変換:** `uv run --locked python manage.py convert_csv_to_fixture` を実行。
    - CSVファイルを `vietnam_research/management/commands/` 配下に配置します。
    - ファイル名は `アプリ名_モデル名.csv`（例: `hospital_cityGroup.csv`）とする必要があります。
- **GMarker IP制限:** `GOOGLE_MAPS_BE_API_KEY` の制限には、開発マシンのグローバルIPv6アドレス（例: `2001:db8::1`）を設定すること。

### 画面テスト

開発環境では `uv sync --locked` で開発用依存を導入し、`uv run --locked playwright install chromium` で Chromium を準備します。`uv run --locked pytest -c e2e/pytest.ini e2e --nomigrations` で実行します。専用のメモリ内 SQLite DB とテスト用設定を使い、開発 DB を変更しません。MySQL 固有のマイグレーションを避けるためモデルからテーブルを作成します。通常の Django テストは引き続き MySQL とマイグレーションを検証します。ブラウザから外部への通信は遮断します。本番サーバーでは開発用依存とブラウザを導入しません。
画面テストは HTTP 応答、リダイレクト、HTML と表示内容を確認し、失敗時は `test-results/` にトレースやスクリーンショットを保存します。画面確認では Bootstrap 5.3.0 をテスト用の固定コピーから読み込みます。CI では HOME の画像を基準と比較します。外部フォントやアイコンを遮断しているため、本番の完全な描画再現ではありません。画像比較の条件と未検証範囲は [e2e/README.md](e2e/README.md) を参照してください。ローカル Windows の画面テストは約1分20秒です。

アプリ単位の実行例: `uv run --locked pytest -c e2e/pytest.ini e2e/test_taxonomy.py --nomigrations`
