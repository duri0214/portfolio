# Ubuntu 本番環境の初回構築・uv初回移行

> 日常更新ではなく、初回構築、uv への初回移行、Apache・cron を停止するメンテナンス時に使用します。通常更新は [README の通常更新手順](../README.md#通常更新) を参照してください。

## uv 初回移行

この手順は uv 初回移行やサーバー構築など、まとまった停止時間を取って行う作業向けです。

#### uv 移行時の進め方（Issue #343）

Ubuntu に [公式手順](https://docs.astral.sh/uv/getting-started/installation/)で uv をインストールし、シェルを再読み込みして `command -v uv` と `uv --version` を確認します。必要なら `~/.local/bin` を PATH に追加します。`python3.12 --version` と `pkg-config --version` を確認し、必要なパッケージを導入します。

```bash
sudo apt update
sudo apt install python3.12 python3.12-dev libmysqlclient-dev pkg-config
```

PR の Ubuntu CI を確認して master にマージした後、本番サーバーで以下の手順を実行します。ブランチへの切り替えは不要です。Apache と portfolio の cron を停止し、旧環境、切り替え前のコミット、DB のバックアップを確保してから取り込みます。

移行後は Django のチェック、DEBUG 設定、Apache のログと画面、主要バッチを確認してから cron を再開します。問題があればサービスを停止したまま、後述の手順で旧環境と切り替え前のソースに戻し、DB に変更があればバックアップからの復旧を判断します。

#### 1. ソースコードの更新（初回移行・停止メンテナンス時）

この手順は uv 初回移行や、Apache・cron を停止して行うメンテナンス向けです。日常更新には使わず、README の [通常更新手順](../README.md#通常更新) を使ってください。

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

#### 2. サーバーセットアップ (権限設定)

サーバー構築時に一度実行し、所有者や権限の不整合が起きた場合にだけ再実行してください。通常更新のたびに実行する必要はありません。
これにより、以降に生成されるファイルも自動的に適切な権限（ACL）を継承します。
.venv は実行ファイルを含むため、一括 `chmod 664` の対象から除外します。
このリポジトリのシェルスクリプトは Git 上で実行可能として管理します。権限設定後も Git と同じ実行権限を保ってください。
`media` に設定するデフォルトACLは、配下で後から作成されるファイルやディレクトリにも継承されます。通常の更新や再起動でACLが自動的に解除されることはありません。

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

初回移行時のみ、既存の `.venv` をリポジトリ外に退避します。退避先が存在しないことを確認してから実行してください。通常更新では `mv` は実行せず、`uv sync` 以降を実行します。uv も Apache や cron が使う `.venv` を作成するため、既存の参照パスは変わりません。

以下のコマンドは1行ずつ実行し、失敗したらそこで止めます。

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

移行時に必要な操作だけを1行ずつ実行し、エラーが出たらそこで止めます。DB の変更前にバックアップを確認してください。`collectstatic` は静的ファイルを変更した場合、`migrate` はDB migrationがある場合に実行します。`clearsessions` は期限切れセッションの整理用で、デプロイごとに行う必要はありません。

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

step2_import_data.sh は `bash` で実行するため、`chmod +x` は不要です。

```bash
uv run --locked --no-sync bash scripts/step2_import_data.sh
```

#### 7. Apache と cron の再開（初回移行・停止メンテナンス後）

```bash
sudo systemctl restart apache2
sudo systemctl status apache2 --no-pager
sudo tail -n 50 /var/log/apache2/error.log

# Apache と同じ www-data ユーザーで Django の設定を確認する
sudo -u www-data /var/www/html/portfolio/.venv/bin/python /var/www/html/portfolio/manage.py shell -c "from django.conf import settings; print(settings.DEBUG)"
```

Django の最後の出力が False であること、Apache が稼働中であること、ログと画面にエラーがないことを確認します。確認が済むまで cron は停止したままにします。問題があれば cron を再開せず原因を調べます。

画面と必要なバッチを確認した後、ubuntu ユーザーで保存した crontab を戻します。cron デーモンは停止していないため、元の設定を登録すると次の実行時刻から portfolio のジョブが動きます。crontab の復元と確認が成功した後にだけ、退避ファイルを削除します。

```bash
crontab "$HOME/portfolio-crontab-before-update" &&
crontab -l | grep -E 'portfolio|certbot' &&
rm -- "$HOME/portfolio-crontab-before-update" "$HOME/portfolio-crontab-paused"
```
