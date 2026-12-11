# Ubuntu 本番環境における portfolio の初期構築と venv から uv への移行

portfolio の初期構築と venv から uv への移行手順です。日々のコード更新は [README の通常更新手順](../README.md#通常更新) を参照してください。

## 手順

### 1. uv と Python の準備

Ubuntu に [公式手順](https://docs.astral.sh/uv/getting-started/installation/)で uv をインストールします。インストール後に `command -v uv` が何も表示しない場合は、`~/.local/bin` を PATH に追加してください。次のコマンドで準備状態を確認します。

```bash
sudo apt update
sudo apt install python3.12 python3.12-dev libmysqlclient-dev pkg-config acl
command -v uv
uv --version
python3.12 --version
pkg-config --version
```

### 2. portfolio のコードを用意する

初期構築ではリポジトリを clone します。

```bash
cd /var/www/html
sudo git clone https://github.com/duri0214/portfolio.git
```

`requirements.txt` を使っている portfolio を uv に移行する場合は、uv 対応を含む変更が `master` に反映された後、既存リポジトリに取り込みます。先にDBをバックアップし、`git rev-parse HEAD` の出力を記録してください。`git status --short` の出力が空であることを確認してから Apache を停止し、次のコマンドを実行します。

```bash
cd /var/www/html/portfolio
git status --short
git rev-parse HEAD
sudo systemctl stop apache2
git pull --ff-only origin master
```

`git status --short` に変更が表示された場合は、pullせずに変更を保全してください。変更をコミットするか退避して作業ツリーを clean にした後、手順を再開します。

### 3. portfolio の権限設定

portfolio の初期構築時に実行します。所有者や権限の不整合が起きた場合は、状態を確認して必要な設定を行います。
.venv は実行ファイルを含むため、一括 `chmod 664` の対象から除外します。
このリポジトリのシェルスクリプトは Git 上で実行可能として管理します。権限設定後も Git と同じ実行権限を保ってください。
`media` に設定するデフォルト ACL は、その配下で後から作成されるファイルやディレクトリに継承されます。

```bash
sudo chown -R ubuntu:www-data /var/www/html/portfolio
sudo find /var/www/html/portfolio -path /var/www/html/portfolio/.venv -prune -o -type d -exec chmod 775 {} +
sudo find /var/www/html/portfolio -path /var/www/html/portfolio/.venv -prune -o -type f -exec chmod 664 {} +
sudo chmod +x /var/www/html/portfolio/scripts/step1_industry_backup.sh /var/www/html/portfolio/scripts/step2_import_data.sh
sudo setfacl -R -d -m u:ubuntu:rwx /var/www/html/portfolio/media
sudo setfacl -R -d -m g:www-data:rwx /var/www/html/portfolio/media
sudo setfacl -R -d -m o::rx /var/www/html/portfolio/media
```

### 4. uv 環境の構築

uv は Apache の設定から参照する `.venv` のパスに環境を作成します。

venv から uv へ移行する場合は、先に `.venv` を退避します。退避先が存在しないことを確認し、1行ずつ実行してください。

```bash
cd /var/www/html/portfolio
test -d .venv
test ! -e /var/www/html/portfolio-venv-before-uv
mv -T .venv /var/www/html/portfolio-venv-before-uv
```

portfolio の初期構築または venv から uv への移行で実行します。失敗したらそこで止めてください。

```bash
cd /var/www/html/portfolio
uv lock --check
uv sync --locked --no-dev --python /usr/bin/python3.12
uv pip check
test ! -e requirements.txt
uv run --locked --no-sync python manage.py check
uv run --locked --no-sync python manage.py migrate
uv run --locked --no-sync python manage.py collectstatic --noinput
uv run --locked --no-sync python manage.py shell -c "from django.conf import settings; assert settings.DEBUG is False"
```

コマンドが失敗した場合や DEBUG の確認が失敗した場合は、Apache を起動せず原因を解消します。`--no-sync` は本番用に同期済みの環境をそのまま使い、開発用依存が追加されることを防ぎます。

venv から uv への移行を戻す場合は Apache を停止したまま、失敗した `.venv` を `/var/www/html/portfolio-venv-after-uv` に退避し、`/var/www/html/portfolio-venv-before-uv` を `.venv` に戻します。ソースも手順2で記録したリビジョンに戻します。DB migration 適用後はコードや環境だけではDBを戻せないため、事前のバックアップから復旧してください。動作確認後、不要になった退避環境を削除できます。

### 5. 管理者アカウントの作成

portfolio の初期構築時に管理者アカウントを作成します。

```bash
uv run --locked --no-sync python manage.py createsuperuser
# ※ ID '1' のユーザーを作成してください
# （vietnam_research 等の一部の fixture が、作成者/管理者として user_id: 1 に依存しています）
```

### 6. 初期データの投入

portfolio の初期データを投入します。空のデータベースを準備した後に実行してください。

インポートスクリプトは、次の処理を順に行います。

- Django のマイグレーションを適用します。
- USA Research、Vietnam Research、GMarker、Shopping、Rental Shop、Soil Analysis、Hospital、Taxonomy、Bank の初期データを投入します。
- 市場・気象などのデータや分析用チャートを取得または生成します。気象 API に接続できない場合、警告を出して続行する処理があります。
- 資産クラスの過去データを取得します。

fixture の依存関係があるため、初期データの投入には以下のスクリプトを使ってください。

**Windows (PowerShell)**

```powershell
.\scripts\step2_import_data.ps1
```

**Linux (bash)**

step2_import_data.sh は `bash` で実行するため、`chmod +x` は不要です。

```bash
uv run --locked --no-sync bash scripts/step2_import_data.sh
```

### 7. Apache の起動確認

```bash
sudo systemctl restart apache2
sudo systemctl status apache2 --no-pager
sudo tail -n 50 /var/log/apache2/error.log

# Apache と同じ www-data ユーザーで Django の設定を確認する
sudo -u www-data /var/www/html/portfolio/.venv/bin/python /var/www/html/portfolio/manage.py shell -c "from django.conf import settings; print(settings.DEBUG)"
```

Django の最後の出力が False であること、Apache が稼働中であること、ログと画面にエラーがないことを確認します。
