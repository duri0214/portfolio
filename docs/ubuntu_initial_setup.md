# Ubuntu 本番環境における portfolio の初期構築と venv から uv への移行

> portfolio の初期構築、venv から uv への移行、および停止メンテナンスの手順です。日々のコード更新は [README の通常更新手順](../README.md#通常更新) を参照してください。

## venv から uv への移行・停止メンテナンス

「1. ソースコードの更新」は、稼働中の portfolio を venv から uv に移行する場合や、停止メンテナンスを行う場合の手順です。

#### venv から uv への移行手順（Issue #343）

Ubuntu に [公式手順](https://docs.astral.sh/uv/getting-started/installation/)で uv をインストールし、シェルを再読み込みして `command -v uv` と `uv --version` を確認します。必要なら `~/.local/bin` を PATH に追加します。`python3.12 --version` と `pkg-config --version` を確認し、必要なパッケージを導入します。

```bash
sudo apt update
sudo apt install python3.12 python3.12-dev libmysqlclient-dev pkg-config
```

PR の Ubuntu CI を確認して master にマージした後、本番サーバーで以下の手順を実行します。ブランチへの切り替えは不要です。Apache と portfolio の cron を停止し、旧環境、切り替え前のコミット、DB のバックアップを確保してから取り込みます。

移行後は Django のチェック、DEBUG 設定、Apache のログと画面、主要バッチを確認してから cron を再開します。問題があればサービスを停止したまま、後述の手順で旧環境と切り替え前のソースに戻し、DB に変更があればバックアップからの復旧を判断します。

#### 1. ソースコードの更新（venv から uv への移行・停止メンテナンス時）

この手順は venv から uv への移行や、Apache・cron を停止して行うメンテナンスで使います。

最初に portfolio の cron ジョブだけを一時停止します。cron デーモン自体は止めず、ubuntu ユーザーで実行してください。変更前の crontab を保存し、portfolio のパスを含む行だけをコメントアウトします。

```bash
(
  set -e
  cd /var/www/html/portfolio
  umask 077
  if test -e "$HOME/portfolio-crontab-before-update"; then
    echo "退避ファイルが既にあります。前回の更新状態を確認してください。"
    exit 1
  fi
  crontab -l > "$HOME/portfolio-crontab-before-update"
  sed '/\/var\/www\/html\/portfolio\//s/^/# paused for portfolio update: /' "$HOME/portfolio-crontab-before-update" > "$HOME/portfolio-crontab-paused"
  crontab "$HOME/portfolio-crontab-paused"
  crontab -l | grep -E 'portfolio|certbot'
  pgrep -af '/var/www/html/portfolio/.venv/bin/python.*manage.py' || echo "portfolio の Django バッチは実行中でありません"
)
```

portfolio の行がコメントアウトされ、certbot など他のジョブが有効なままであることを確認します。実行中の Django バッチが表示された場合は、完了を待ってから続けてください。
退避ファイルが既にある場合は上書きせず、前回の更新で cron が停止したままか確認してから復旧してください。

ソースの確認と pull は別々に行います。先に Apache を停止し、現在のリビジョンと作業ツリーを確認してください。git diff はページャーを無効にして表示します。このブロックには pull を含めていないため、差分を確認してから次へ進めます。

```bash
cd /var/www/html/portfolio
sudo systemctl stop apache2
git rev-parse HEAD  # 復旧用に記録
git status --short --untracked-files=all
git --no-pager diff --stat
git --no-pager diff --summary
git --no-pager diff
```

git diff --summary に scripts/step1_industry_backup.sh または scripts/step2_import_data.sh の実行権限だけが表示され、git --no-pager diff で内容変更がない場合は、git ls-tree HEAD のモードを確認します。この2ファイルが Git 上で 100755 と記録されている場合は、chmod +x で実行権限を合わせます。

```bash
git ls-tree HEAD -- scripts/step1_industry_backup.sh scripts/step2_import_data.sh
chmod +x scripts/step1_industry_backup.sh scripts/step2_import_data.sh
git status --short
```

他の内容変更や未追跡ファイルは一括で破棄しないでください。collectstatic の出力が static/ 配下の未追跡ファイルとして表示されることがあります。未追跡ファイルは、pull で取得する追跡ファイルと同じパスにある場合に pull を妨げます。内容と用途を確認し、git clean -fd や git reset --hard は使わず、pull が上書きを報告した場合は対象だけを調べます。

差分を確認し、pull を妨げる変更が解消した後に、次を実行します。

```bash
git pull --ff-only origin master
```

pull が失敗した場合は続きの更新コマンドを実行せず、エラーと対象ファイルを確認します。

## portfolio の環境構築

#### 2. portfolio の権限設定

portfolio の初期構築時に実行します。所有者や権限の不整合が起きた場合は、状態を確認して必要な設定を行います。
.venv は実行ファイルを含むため、一括 `chmod 664` の対象から除外します。
このリポジトリのシェルスクリプトは Git 上で実行可能として管理します。権限設定後も Git と同じ実行権限を保ってください。
`media` に設定するデフォルト ACL は、その配下で後から作成されるファイルやディレクトリに継承されます。

```bash
sudo chown -R ubuntu:www-data /var/www/html/portfolio
sudo find /var/www/html/portfolio -path /var/www/html/portfolio/.venv -prune -o -type d -exec chmod 775 {} +
sudo find /var/www/html/portfolio -path /var/www/html/portfolio/.venv -prune -o -type f -exec chmod 664 {} +
sudo chmod +x /var/www/html/portfolio/scripts/step1_industry_backup.sh /var/www/html/portfolio/scripts/step2_import_data.sh
sudo apt update && sudo apt install acl -y
sudo setfacl -R -d -m u:ubuntu:rwx /var/www/html/portfolio/media
sudo setfacl -R -d -m g:www-data:rwx /var/www/html/portfolio/media
sudo setfacl -R -d -m o::rx /var/www/html/portfolio/media
```

#### 3. uv による本番環境の構築

uv は Apache や cron の設定から参照する `.venv` のパスに環境を作成します。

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

コマンドが失敗した場合や DEBUG の確認が失敗した場合は、Apache を起動せず原因を解消します。portfolio の cron を停止した場合は、cron も停止したままにします。`--no-sync` は本番用に同期済みの環境をそのまま使い、開発用依存が追加されることを防ぎます。

venv から uv への移行を戻す場合は Apache と portfolio の cron を停止したまま、新しい `.venv` を別名に退避し、`/var/www/html/portfolio-venv-before-uv` を元の `.venv` に戻します。ソースも記録したリビジョンに戻してから起動を確認します。マイグレーション済みの場合、コードや環境を戻すだけでは DB は戻らないため、適用した変更に応じて事前の DB バックアップからの復旧を判断してください。新環境の動作確認後に旧環境を削除できます。

#### 4. スーパーユーザーの作成

portfolio の初期構築時に管理者アカウントを作成します。

```bash
uv run --locked --no-sync python manage.py createsuperuser
# ※ ID '1' のユーザーを作成してください
# （vietnam_research 等の一部の fixture が、作成者/管理者として user_id: 1 に依存しています）
```

#### 5. データのインポート手順

portfolio の初期データを投入します。空のデータベースを準備した後に実行してください。

インポートスクリプトは、次の処理を順に行います。

- Django のマイグレーションを適用します。
- USA Research、Vietnam Research、GMarker、Shopping、Rental Shop、Soil Analysis、Hospital、Taxonomy、Bank の初期データを投入します。
- 市場・気象などのデータや分析用チャートを取得または生成します。気象 API に接続できない場合、警告を出して続行する処理があります。
- 資産クラスの過去データを取得します。

fixture の依存関係があるため、個別に実行する場合もスクリプト内の順序に従ってください。

手動実行の代わりに、以下のスクリプトで一括実行できます。

**Windows (PowerShell)**

```powershell
.\scripts\step2_import_data.ps1
```

**Linux (bash)**

step2_import_data.sh は `bash` で実行するため、`chmod +x` は不要です。

```bash
uv run --locked --no-sync bash scripts/step2_import_data.sh
```

#### 6. Apache の起動確認と cron の復元

```bash
sudo systemctl restart apache2
sudo systemctl status apache2 --no-pager
sudo tail -n 50 /var/log/apache2/error.log

# Apache と同じ www-data ユーザーで Django の設定を確認する
sudo -u www-data /var/www/html/portfolio/.venv/bin/python /var/www/html/portfolio/manage.py shell -c "from django.conf import settings; print(settings.DEBUG)"
```

Django の最後の出力が False であること、Apache が稼働中であること、ログと画面にエラーがないことを確認します。portfolio の cron を停止した場合は、確認が済むまで停止したままにします。問題があれば cron を再開せず原因を調べます。

セクション1で退避した crontab がある場合は、画面と必要なバッチを確認した後に ubuntu ユーザーで復元します。cron デーモン自体は停止していないため、元の設定を登録すると次の実行時刻から portfolio のジョブが動きます。復元と確認が成功した後にだけ、退避ファイルを削除します。

```bash
if test -f "$HOME/portfolio-crontab-before-update"; then
  crontab "$HOME/portfolio-crontab-before-update" &&
  crontab -l | grep -E 'portfolio|certbot' &&
  rm -- "$HOME/portfolio-crontab-before-update" "$HOME/portfolio-crontab-paused"
fi
```
