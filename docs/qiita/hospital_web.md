---
title: 昔つくった病院事務VBAのWeb版をつくろう！
tags: Django 帳票 選挙 病院 事務作業の効率化
author: YoshitakaOkada
slide: false
---
## はじめに
https://qiita.com/YoshitakaOkada/items/8100db539b0359aa8641

のつづきで、Web化したもの。
やりとりしてたのが2014年なので10年越しのWeb化である。あの当時のスキルレベルを振り返るとなつかしいな。

適用するのはおなじみ、ポートフォリオ（hospital）だ

https://github.com/duri0214/portfolio/tree/master/hospital

## 不在者投票事務のWeb化

### 要望
不在者投票の選挙事務業務効率化について

#### 関わる人
※ここで「わたし」と書いてあるのは僕じゃなくて依頼主のこと
※太字が主な事務処理関係者

- **選管**
- 病院
- **管理課（わたし）**
- **病棟担当者（ケースワーカー）**
- 患者
- 病棟看護師

#### 選挙期間のタイムライン
```mermaid
sequenceDiagram
    participant 患者
    participant 病院
    participant 選管
    病院 ->> 患者: 不在者投票の日程を決めて周知と貼り出し
    患者 ->> 病院: 投票日前に病棟から投票用紙等の請求依頼
    病院 ->> 病院: 住所チェック
    病院 ->> 病院: 病棟名、投票区名、取込日、選挙人住所、選挙人氏名、選挙人生年月日を請求者名簿に入力
    病院 ->> 選管: 請求者名簿の提出
    選管 ->> 病院: 各市区選管から投票用紙を受け取る
    病院 ->> 患者: 投票用紙を病棟ごとに仕分けし、交付
    病院 ->> 病院: 請求の方法、代理請求依頼日、請求月日、受領日を事務処理簿に入力
    患者 ->> 病院: （※アプリ業務の対象外）投票
    病院 ->> 病院: 投票日、投票場所、立会人、代理投票申請有無を事務処理簿に入力
    病院 ->> 選管: 送致用封筒で送致
    病院 ->> 病院: 投票人数×727円を経費として請求書作成
    病院 ->> 選管: 不在者投票事務処理簿、経費請求書の提出
```

1. 選挙告示日
    - 病院で行う不在者投票の日程を決めて周知と貼り出し
1. 投票日前
    - 病棟からわんさかやってくる請求者名簿の処理、各市区選管へ郵送、持ち込み
    - 各市区選管から投票用紙を受取り、市区別のものを病棟ごとに仕分け（※受付期間は定めているが、受付期間終了後でも申し出があれば断れないため随時追加がでてきて、投票用紙の処理と同時並行で追加の人の請求処理もする。しんどい）
    - 事務処理簿に”請求の方法”、”代理請求の依頼を受けた月日”、”請求月日”、”受領日”（投票用紙の）の項目を随時入力する
1. 投票日～投票用紙提出
    - 2日間にわけて投票場所を設置し、立会い、追加があれば請求事務
    - 投票封筒に記載された立会人を事務処理簿に入力
    - 投票日、投票場所も入力
1. 選挙後
    - 実際に投票した人数×727円を経費として請求できるので、退院や棄権を除いた人数を集計し、請求書作成。人数間違うと大変

1～2: 選挙告示日から投票日前まで
- 行政
    - 選挙します！ 不在者投票認可施設だから病院で選挙事務してね！
- 病院
    - 選挙権のある入院患者さん、代理で手続きするから名乗り出てね！
- 病棟担当者
    - 病棟別で意思表示のある患者さんの住所調べて、名前と生年月日を名簿にかくよ！管理課にﾌｧｯｸｽする！
- 管理課（病棟からのﾌｧｯｸｽを選管に提出できるように処理）
    - 請求者名簿を病棟別→市区別にまとめなおし
    - 投票済み用紙と一緒に送る事務処理簿にも随時項目を入力

3: 管理課にて投票日～投票用紙提出まで
- 手書き（下図左端ピンク部分）がFAXで返却されてくる
- 請求者名簿.xls（下図左端水色部分） に入力
    - 選挙管理委員会に要提出
    - 住所、氏名、生年月日、備考に病棟名（備考は提出時空欄にする）
    - 住所チェックする
        - 病院のオーダリング端末の患者情報マスタ
        - ネット検索（読みが難しい地域名など。あとは特にマンション名とか。そのとき賃貸サイトとかに飛んで、よくネットワーク管理者にブロックされる）
    - 後から追加の場合は、すでに提出している人とは別で印刷するので、同じ区でも日付ごとで分けないといけない　→提出済みかどうかをステータス管理すればよさそう
![image.png](https://qiita-image-store.s3.ap-northeast-1.amazonaws.com/0/94562/fed512eb-1ffb-7390-e979-8f20ca59c013.png)
- 不在者投票事務処理簿について
    - 選挙管理委員会に要提出
    - 提出先の各市区選管ごとに印刷する（なぜ市区ごとにシートがわかれている？: 1ページぶんの帳票デザインをタテにコピーしてハンドコピーしているからシートがわかれている。つまりdb化されればこれら複数のシートは不要になる）
    - 提出用のファイルなので不要な文字は書けないが、A列に白文字で病棟名を書いている<br><img width="150" src="https://qiita-image-store.s3.ap-northeast-1.amazonaws.com/0/94562/a433f908-1b29-893f-6268-bf335034ce16.png">
![image.png](https://qiita-image-store.s3.ap-northeast-1.amazonaws.com/0/94562/fe882dd2-5946-1dd9-48bc-e500ad9c67b6.png)
- 管理経費請求書について![image.png](https://qiita-image-store.s3.ap-northeast-1.amazonaws.com/0/94562/527a3eb5-7ae7-ff26-fb6f-4eb55e8c2f53.png)

:::note info
ほら、ちゃんと「選挙管理委員会に提出せぇ」って様式があるんだよ
![image.png](https://qiita-image-store.s3.ap-northeast-1.amazonaws.com/0/94562/ac88132a-a089-de96-f278-3e73b3a5f05d.png)
:::

### アプリケーションのベースをつくる
このあたり見て

https://qiita.com/YoshitakaOkada/items/d1e14776040e64cd1434#django%E3%82%A2%E3%83%97%E3%83%AA%E3%82%B1%E3%83%BC%E3%82%B7%E3%83%A7%E3%83%B3%E3%81%AE%E6%96%B0%E8%A6%8F%E4%BD%9C%E6%88%90

<img width=500 src="https://qiita-image-store.s3.ap-northeast-1.amazonaws.com/0/94562/bb35a05a-07a7-1920-a998-20f996d1543b.png">

### modelとseederをつくる
心臓部分だ
![image.png](https://qiita-image-store.s3.ap-northeast-1.amazonaws.com/0/94562/c3d64e48-a721-1e47-302a-ee2e12756d5d.png)

#### models.py

https://github.com/duri0214/portfolio/blob/master/hospital/models.py

#### 病棟名マスタ

https://github.com/duri0214/portfolio/blob/master/hospital/fixtures/ward.json
#### 市区名マスタ

https://github.com/duri0214/portfolio/blob/master/hospital/fixtures/city.json
#### 看護師・患者マスタ
（※portfolioの既存のシーダーに追記している）

https://github.com/duri0214/portfolio/blob/master/vietnam_research/fixtures/group.json

https://github.com/duri0214/portfolio/tree/master/vietnam_research/fixtures
#### 患者属性マスタ

https://github.com/duri0214/portfolio/blob/master/hospital/fixtures/userattribute.json

#### 選挙名マスタ

https://github.com/duri0214/portfolio/blob/master/hospital/fixtures/election.json

#### 選挙場所マスタ

https://github.com/duri0214/portfolio/blob/master/hospital/fixtures/voteplace.json

### CRUD
#### forms.py

https://github.com/duri0214/portfolio/blob/master/hospital/forms.py

#### create.html

https://github.com/duri0214/portfolio/blob/master/hospital/templates/hospital/election_ledger/create.html

#### index.html

https://github.com/duri0214/portfolio/blob/master/hospital/templates/hospital/index.html

#### detail.html

https://github.com/duri0214/portfolio/blob/master/hospital/templates/hospital/election_ledger/detail.html

#### update.html

https://github.com/duri0214/portfolio/blob/master/hospital/templates/hospital/election_ledger/update.html

#### delete.html

https://github.com/duri0214/portfolio/blob/master/hospital/templates/hospital/election_ledger/delete.html

#### urls.py

https://github.com/duri0214/portfolio/blob/master/hospital/urls.py

#### views.py

https://github.com/duri0214/portfolio/blob/master/hospital/views.py

### 帳票のExport
#### 請求者名簿
##### export_report.py

https://github.com/duri0214/portfolio/blob/master/hospital/domain/service/export_report.py

##### billing_list.xlsx

[帳票テンプレートをGitHubで見る](https://github.com/duri0214/portfolio/blob/master/hospital/domain/service/xlsx/billing_list.xlsx)
![image.png](https://qiita-image-store.s3.ap-northeast-1.amazonaws.com/0/94562/95210fc1-55e4-001c-64f8-91463daa28f7.png)

##### export_report.py

https://github.com/duri0214/portfolio/blob/master/hospital/domain/valueobject/export_report.py

##### base.html
※portfolioのものだが必要な箇所だけ加筆した

https://github.com/duri0214/portfolio/blob/master/hospital/templates/hospital/base.html

##### index.html

https://github.com/duri0214/portfolio/blob/master/hospital/templates/hospital/index.html

##### urls.py

https://github.com/duri0214/portfolio/blob/master/hospital/urls.py

##### views.py

https://github.com/duri0214/portfolio/blob/master/hospital/views.py

##### requirements.txt

https://github.com/duri0214/portfolio/blob/master/pyproject.toml

#### 不在者投票事務処理簿
まぁテンプレートが違うだけなんで同じように作ってください

:::note warn
TODOではあるが、改善案ぐらいのテンションにしておこう
- 住所チェック（病院のオーダリング端末の患者情報マスタ、ネット検索）
- 後から追加の場合は、同じ区でも日付ごとで分けないといけない
    - 提出済みかどうかをステータス管理すればよさそう
:::


## ナーススケジューリング

### 紙の月間希望表を画面にする

居酒屋でアルバイトをしていたとき、メンバーを行、1日から31日までの日付を列にした紙の表に、休み希望の「×」や勤務希望の「○」を書き込む様子を見ました。病院で勤務表を担当した経験ではありませんが、希望を集めた後に勤務日ごとの人数をそろえ、全体を調整する手間を画面上で扱えないかと考えました。

勤務表タブでは、メンバーごとの行と月の日付の列からなるグリッドに希望を記録します。セルをクリックすると「未指定 → 休み希望（×） → 勤務希望（○） → 未指定」と切り替わり、確定した勤務予定は緑で表示されます。自動作成の後も、勤務予定を個別に追加・変更・削除できます。

<img src="https://raw.githubusercontent.com/duri0214/portfolio/master/hospital/static/hospital/images/nurse-schedule-sample.png" alt="サンプル看護師5名の月間勤務表。休み希望、勤務希望、確定勤務を色と記号で表示している" width="25%">

*サンプルデータで表示した月間勤務表。実在のスタッフ名や勤務データは含めていません。*

### CP-SATで勤務を割り当てる

自動作成では、毎週適用する基本勤務曜日を選びます。勤務希望の日は、その曜日以外でも割り当て対象に加えます。登録済みのメンバーだけを使い、対象日ごとに必要人数をちょうど割り当てます。実行すると選択月の既存勤務予定を結果に置き換えるため、必要な調整は個別編集で行います。

必ず守る条件と、できるだけ満たす希望を分けています。

- 各日の必要人数を満たす
- 休み希望の日には割り当てない
- 画面で指定した最低経験者数を確保する
- 指導が必要な看護師が勤務する日は、指導可能な看護師も配置する
- 看護師ごとの最大連続勤務日数を守り、対象月の前後に確定した勤務も考慮する
- 勤務希望を最優先し、契約稼働率に応じた月間勤務目標、土日勤務の負担の順で調整する

条件が両立しない場合は、ハード制約を自動で緩めず、勤務予定を保存しません。月間勤務数と週末勤務の公平性は、全員を同じ回数にするのではなく、登録された契約稼働率の比率を目標にします。祝日データは持っていないため、公平性の対象は土日に限ります。

### CP-SATとNumPyの役割

看護師と日付の組み合わせごとに、勤務するかどうかを表す変数を作り、必要人数や休み希望などの制約を設定します。勤務希望、契約稼働率に応じた月間勤務数、週末勤務の負担も目的関数に含めます。

OR-ToolsのCP-SATは、整数変数と制約、目的関数を受け取り、条件を満たす割り当てを探索するソルバーです。病院固有の勤務ルールまで自動で用意されるわけではありません。経験者や指導者の条件、希望の優先順位などはアプリ側で定義します。アプリは OPTIMAL と FEASIBLE のどちらも受け付けるため、割り当てが得られたことと最適性が証明されたことは区別します。

NumPyは多次元配列と配列演算を扱うライブラリです。勤務表のデータ集計や独自の探索処理をNumPyで実装することはできますが、NumPy自体は制約充足ソルバーではありません。候補の探索、制約を満たすかの判定、希望や公平性の最適化まで自作する場合と比べ、CP-SATでは条件と目的をモデルにし、探索をソルバーに任せられます。

### 現在の実装範囲

各日は「勤務する／しない」の単一枠として扱います。日勤・夜勤などの勤務区分、資格別の配置、勤務間の休息時間、祝日の判定は未実装です。一方、経験年数による最低人数、明示的に登録する指導者の配置、看護師ごとの最大連続勤務日数は制約として実装しています。実際の勤務に必要な条件を網羅したり、法令や就業規則への適合を保証したりするものではありません。

### 実装ソース

自動割当のモデル、制約、目的関数:

https://github.com/duri0214/portfolio/blob/master/hospital/domain/service/nurse_schedule.py

データモデル、フォーム、ビューなどの病院アプリ実装:

https://github.com/duri0214/portfolio/tree/master/hospital

勤務表の月間グリッド、自動作成フォーム、個別編集画面:

https://github.com/duri0214/portfolio/tree/master/hospital/templates/hospital/nurse_workday

選挙事務と勤務表をまとめるトップ画面:

https://github.com/duri0214/portfolio/blob/master/hospital/templates/hospital/index.html

参考資料:

- [OR-Tools: Employee Scheduling](https://developers.google.com/optimization/scheduling/employee_scheduling)
- [NumPy: What is NumPy?](https://numpy.org/doc/stable/user/whatisnumpy.html)
