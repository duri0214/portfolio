# Ubuntu 本番環境における portfolio の初期構築と venv から uv への移行

portfolio の初期構築と venv から uv への移行手順です。日々のコード更新は [README の通常更新手順](../README.md#通常更新) を参照してください。

## 手順

### 1. uv と Python のインストール

uv は公式インストール手順に従ってインストールします。

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

`uv` が見つからない場合は `~/.local/bin` を PATH に追加してから、確認コマンドを実行します。

```bash
command -v uv
uv --version
```

Python とビルドに必要な Ubuntu パッケージをインストールし、利用できることを確認します。

```bash
sudo apt update
sudo apt install python3.12 python3.12-dev libmysqlclient-dev pkg-config acl
python3.12 --version
pkg-config --version
```

### 2. ソースコードの取得

初期構築ではリポジトリを clone します。

```bash
cd /var/www/html
sudo git clone https://github.com/duri0214/portfolio.git
```

`requirements.txt` を使っている環境を uv に移行する場合は、`requirements.txt` から uv へ移行するPR（例: [PR #1150](https://github.com/duri0214/portfolio/pull/1150)）が `master` ブランチにマージされた後に作業します。

作業前にDBをバックアップします。移行に失敗した場合に移行前のコードへ戻せるよう、コマンドに表示される現在のコミットIDを手元に控えます。作業ツリーに変更がないことを確認してから Apache を停止します。

```bash
cd /var/www/html/portfolio

# 表示されたIDを手元に控え、移行失敗時に戻すコミットとして使う
git rev-parse HEAD

# 空なら作業ツリーに変更なし。出力があればpullせず変更を保全
git status --short

# uv 移行中のアクセスを止める
sudo systemctl stop apache2

# master の最新コードを取り込む
git pull --ff-only origin master
```

`git status --short` に変更が表示された場合は、pullせずに変更を保全してください。変更をコミットするか退避し、作業ツリーに変更がない状態にしてから手順を再開します。

### 3. ファイル権限の設定

初期構築時は、Git 操作をする `ubuntu` と Apache の実行ユーザー `www-data` の両方がアプリのファイルを読めるようにします。ディレクトリには入るための実行権限を付けます。`media` はユーザーがアップロードしたファイルの保存先なので、Apache が読み書きできるようにします。移行時や権限エラー時は、現在の所有者と権限を確認してから不足分を設定してください。

`.venv` は Python の実行ファイルを含むため、通常ファイルと同じ権限に変更しません。シェルスクリプトには実行権限が必要です。`setfacl -d` は `media` 内に後から作るファイルやディレクトリにも、`ubuntu` と Apache の実行ユーザー `www-data` の権限を引き継がせます。`o::rx` はそれ以外のユーザーに読み取りとディレクトリ移動だけを許可します。

```bash
sudo chown -R ubuntu:www-data /var/www/html/portfolio
sudo find /var/www/html/portfolio -path /var/www/html/portfolio/.venv -prune -o -type d -exec chmod 775 {} +
sudo find /var/www/html/portfolio -path /var/www/html/portfolio/.venv -prune -o -type f -exec chmod 664 {} +

sudo chmod +x /var/www/html/portfolio/scripts/step1_industry_backup.sh
sudo chmod +x /var/www/html/portfolio/scripts/step2_import_data.sh

sudo setfacl -R -d -m u:ubuntu:rwx /var/www/html/portfolio/media
sudo setfacl -R -d -m g:www-data:rwx /var/www/html/portfolio/media
sudo setfacl -R -d -m o::rx /var/www/html/portfolio/media
```

### 4. uv 環境の構築

uv は依存ライブラリを `.venv` にインストールします。Apache もこの場所の Python を使うため、移行後も同じパスで環境を作ります。

venv から uv へ移行する場合は、移行前の仮想環境を `/var/www/html/portfolio-venv-before-uv` へ移し、失敗時に戻せるよう残します。このパスが既に使われている場合は、以前の退避環境を確認し、上書きせずに作業を止めてください。

```bash
cd /var/www/html/portfolio

# venv から uv への移行時だけ実行。移行元の仮想環境があることを確認
test -d .venv

# バックアップ用の /var/www/html/portfolio-venv-before-uv が未使用であることを確認
test ! -e /var/www/html/portfolio-venv-before-uv
```

退避先が存在しないことを確認できたら、仮想環境を移動します。

```bash
mv -T .venv /var/www/html/portfolio-venv-before-uv
```

初期構築または venv から uv への移行時に実行します。`uv lock --check` は依存関係の定義とロックファイルが一致するか調べ、`uv sync` はロックファイルどおりに本番用ライブラリを `.venv` に入れます。以降の `--no-sync` は各管理コマンドのたびに依存を変更しない指定です。失敗したらそこで止めてください。

```bash
cd /var/www/html/portfolio

uv lock --check
uv sync --locked --no-dev --python /usr/bin/python3.12
uv pip check

# requirements.txt からの依存管理が残っていないことを確認
test ! -e requirements.txt

uv run --locked --no-sync python manage.py check

# Django の未適用 migration をデータベースへ適用
uv run --locked --no-sync python manage.py migrate

# アプリで使う画像やCSSを公開用ディレクトリへコピー
uv run --locked --no-sync python manage.py collectstatic --noinput

# 本番では DEBUG が False であることを確認
uv run --locked --no-sync python manage.py shell -c "from django.conf import settings; assert settings.DEBUG is False"
```

コマンドが失敗した場合は Apache を起動せず原因を解消してください。

uv 移行に失敗した場合は Apache を停止したまま、uv が作った `.venv` を `/var/www/html/portfolio-venv-after-uv` に移し、退避しておいた venv を `/var/www/html/portfolio-venv-before-uv` から `.venv` に戻します。手順2で手元に控えたコミットIDを使い、コードも移行前に戻してください。DB migration を適用済みならコードだけ戻してもDBは戻らないため、事前のDBバックアップから復元します。旧環境で起動を確認してから、不要になった退避環境を削除します。

### 5. 管理者アカウントの作成

管理者アカウントを作成します。

```bash
# ID 1 のユーザーが一部の初期データで作成者・管理者として必要です。

uv run --locked --no-sync python manage.py createsuperuser
```

### 6. 初期データの投入

初期データを投入します。新規のデータベースに入れるため、空のデータベースを準備してから実行してください。

インポートスクリプトは、次の処理を順に行います。

- Django のマイグレーションを適用します。
- USA Research、Vietnam Research、GMarker、Shopping、Rental Shop、Soil Analysis、Hospital、Taxonomy、Bank の初期データを投入します。
- 市場・気象などのデータや分析用チャートを取得または生成します。気象 API に接続できない場合、警告を出して続行する処理があります。
- 資産クラスの過去データを取得します。

初期データは、アプリ間の依存順に読み込む必要があります。以下のスクリプトが順番に投入します。

**Windows (PowerShell)**

```powershell
.\scripts\step2_import_data.ps1
```

**Linux (bash)**

次のコマンドは `bash` でスクリプトを読み込むため、ファイルに実行権限を付けずに実行できます。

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

Django の最後の出力が `False`（本番でデバッグ画面を表示しない設定）であること、Apache が稼働中であること、ログと画面にエラーがないことを確認します。
