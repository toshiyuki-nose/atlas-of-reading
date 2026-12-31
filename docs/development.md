# ローカル起動と確認

Windows PowerShell でリポジトリ直下から実行する。既存の backend/.venv と frontend/node_modules を使用する。初回のみ README の Python セットアップと frontend での `npm.cmd ci` が必要。

## 環境を選ぶ

| 用途 | ATLAS_ENV | 保存先 | 停止後 |
| --- | --- | --- | --- |
| 開発 | mysql-dev | atlas-reading-dev の専用MySQL、127.0.0.1:13308 | 開発ボリュームに保持 |
| テスト | mysql-test | atlas-reading-test の専用MySQL、127.0.0.1:13307 | テストボリュームに保持 |
| レビュー | sqlite-review | APIプロセス内のSQLite | 消去 |
| 実利用 | 使用不可 | 未構築。production も拒否 | 対象外 |

すべて架空データ専用。APIと画面はそれぞれ1つだけ起動し、切り替え時は旧APIと旧コンテナを止める。8000・5173番が使用中なら既存プロセスを止めず中断する。切り替え後は画面を再読み込みし、環境名を確認する。画面を開いたまま別の環境に切り替えると、古い画面の登録は412になる。APIを直接使う場合も、POSTの X-Atlas-Environment に確認済みの環境名を指定する。

## 開発用MySQLの再開

Docker Desktop 起動後、desktop-linux がローカルを指し、13308番が空き、対象が atlas-reading-dev-mysql-1 だけであることを確認する。既存のテスト用とはファイルとプロジェクト名を必ずセットで区別する。

```powershell
docker --context desktop-linux compose -f compose.dev.yaml -p atlas-reading-dev ps -a
docker --context desktop-linux compose -f compose.dev.yaml -p atlas-reading-dev start mysql
docker --context desktop-linux compose -f compose.dev.yaml -p atlas-reading-dev ps
```

healthy を確認したら専用ターミナルで起動する。画面の起動はレビュー手順のターミナル2と共通。

```powershell
Set-Location backend
$env:ATLAS_ENV = 'mysql-dev'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

終了は Ctrl+C でAPIと画面を止め、リポジトリ直下で次を実行する。

```powershell
docker --context desktop-linux compose -f compose.dev.yaml -p atlas-reading-dev stop -t 45 mysql
```

### 開発用の初回だけ

このPCでは作成済み。別の新規環境でのみ、同名プロジェクト・ボリュームがないことを確認し、下記テスト用の秘密ファイル生成手順の2つのファイル名を `.env.mysql-dev-app` と `.env.mysql-dev-root` に置き換えて新規生成する。テスト用の値を流用しない。その後、次を実行する。

```powershell
docker --context desktop-linux compose -f compose.dev.yaml -p atlas-reading-dev config --quiet
docker --context desktop-linux compose -f compose.dev.yaml -p atlas-reading-dev up -d --no-deps --no-recreate --wait mysql
```

空の開発ボリュームの初回のみ、読み取り専用マウントのDDLと架空ユーザーを投入する。Windows版やテスト用データのコピーは不要。既存ボリュームへのDDL反映や再初期化は行わない。

## レビュー用の隔離環境

ターミナル 1 で次を実行する。

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m unittest -v test_mvp
.\.venv\Scripts\python.exe test_mvp.py
```

メモリ内 SQLite を使うテスト用 API が起動する。8000 番で起動成功したことを必ず確認する。競合時は既存サービスに接続せず中止する。停止時にテストデータは消える。MySQL 固有の型、照合順序、外部キー、日時の自動設定は再現していない。

ターミナル 2 で次を実行する。

```powershell
Set-Location frontend
npm.cmd run lint
npm.cmd run build
npm.cmd run dev
```

[画面](http://127.0.0.1:5173/) で書籍とテーマを追加し、「メモを書く」で登録する。複数の本から同じテーマにメモを追加し、テーマ選択で対象だけが表示されることを確認する。終了時は両方のターミナルで Ctrl+C を押す。

## 接続先の確認

通常APIは backend/.env を読み込まない。ATLAS_ENV が未設定・未知の場合や専用DBの照合に失敗した場合、DBを使うAPIは503を返す。Windows版への自動切替はない。/health はプロセスの応答だけを確認する。SQLiteレビューの /health/db は sqlite-review を返す。

## ENV-001 テスト用MySQLの再起動（PowerShell 7、リポジトリ直下）

現在のPCには停止済みのテストコンテナと開発コンテナが各1件ある。Docker Desktopの起動が他の作業に影響しないことを確認し、desktop-linux がローカルを指すこと、13307 が未使用であることを確認する。

```powershell
docker desktop start
docker --context desktop-linux compose -f compose.test.yaml -p atlas-reading-test ps -a
```

対象が atlas-reading-test-mysql-1 のみであることを確認してから再開する。

```powershell
docker --context desktop-linux compose -f compose.test.yaml -p atlas-reading-test start mysql
docker --context desktop-linux compose -f compose.test.yaml -p atlas-reading-test ps
```

healthy と 127.0.0.1:13307 を確認する。テスト用の専用ターミナルで次を実行する。

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m unittest test_environment test_mvp
$env:ATLAS_ENV = 'mysql-test'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

[接続確認](http://127.0.0.1:8000/health/db) が mysql-test を返し、書籍一覧が取得できることを確認する。確認用APIは表の存在までは検査しない。テスト専用で保存内容は停止後も残る。実データは入力しない。終了時は Ctrl+C でAPIを止めて専用ターミナルを閉じ、リポジトリ直下で次を実行する。

```powershell
docker --context desktop-linux compose -f compose.test.yaml -p atlas-reading-test stop -t 45 mysql
```

停止しても専用ボリュームの内容は残る。Docker全体の停止は自分で起動し他の利用がない場合に限る。撤去時は対象のラベルとデータの要否を確認し、共有イメージ、全体の prune、他プロジェクトのリソースには触れない。

### テスト用の初回だけ

以下は空のDBを作成するまでの手順で、テーブルとサンプルの自動投入は含まない。既存の同名プロジェクト、ボリューム、秘密ファイルがない端末用。既存ボリュームのパスワードはファイル再作成では変わらない。ローカルの秘密ファイルは平文なのでアクセスを限定し、共有・コミットしない。

```powershell
foreach ($name in '.env.mysql-test-app','.env.mysql-test-root') {
  git check-ignore -q -- $name
  if ($LASTEXITCODE -ne 0 -or (Test-Path -LiteralPath $name)) {throw "Check ignored secret file: $name"}
}
foreach ($name in '.env.mysql-test-app','.env.mysql-test-root') {
  $bytes = [byte[]]::new(32)
  [Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
  [IO.File]::WriteAllText((Join-Path (Get-Location) $name),[Convert]::ToHexString($bytes))
}
docker --context desktop-linux compose -f compose.test.yaml -p atlas-reading-test config --quiet
docker --context desktop-linux compose -f compose.test.yaml -p atlas-reading-test up -d --no-deps mysql
```

## 第6段階の復元試験（Windows・架空データ限定）

レビュー用APIとReactを止め、他の書き込みも止まっていることを確認する。専用MySQLだけを起動した状態で、リポジトリ直下から実行する。PowerShell 7、同じWindowsユーザー、ローカルDocker Desktop、Composeで固定したイメージが必要。

```powershell
.\backend\.venv\Scripts\python.exe backend\backup_drill.py
```

成功時に表示されたファイル名を控える。テスト用8表を2回出力して一致を確認し、Windows DPAPIで暗号化したファイルを Git 除外の `.local/atlas-backups/` に新規保存する。平文SQLをファイル化しない。バックアップは自動削除しない。次は自分で作成したファイルだけを指定する。

```powershell
docker --context desktop-linux compose -f compose.test.yaml -p atlas-reading-test stop -t 45 mysql
$file = Read-Host '保存した .dpapi ファイル名のみ'
.\backend\.venv\Scripts\python.exe backend\backup_drill.py --verify $file
```

検証は別の一時MySQLで行う。ネットワークなし、公開ポートなし、データ領域はtmpfs。空のDBであることを確認してから投入し、再出力と照合する。異常時も切り替えや元DBへの書き戻しは行わない。正常終了時は一時コンテナを停止し自動削除する。強制中断時は表示された一時コンテナ名とIDを照合して残存を確認する。

対象は現行の8表のみ。アカウント権限、ルーチン、イベント、添付、外部索引は対象外。DPAPIの復号は現在のユーザープロファイルに依存する。同じドライブのコピーでは端末・ディスク喪失に備えられない。実利用や別端末での復旧には別途設計が必要。

## QA-001 ローカル一括検証

リポジトリ直下から実行する。backend の仮想環境と frontend のローカル依存が必要。通常モードでは親の ATLAS_ENV を引き継がず、MySQL の統合テストをスキップする。

```powershell
.\backend\.venv\Scripts\python.exe -B backend/run_qa.py
```

バックエンドのテスト、React の lint、ビルドを順に実行する。ビルドには専用の一時ディレクトリを使い、既存の dist は変更しない。失敗時はそこで停止し、終了コードが非ゼロになる。

## QA-001 MySQL

上記のテスト用MySQLを再開し、healthy を確認する。テスト用ユーザー行（id=1）が必要。リポジトリ直下から、専用のPowerShellで実行する。

```powershell
.\backend\.venv\Scripts\python.exe -B backend/run_qa.py --mysql-test
```

通常モードの検証後、専用の子プロセスで統合テスト4件の成功を確認する。コンテナの起動・停止は自動化していない。専用コンテナとDBの識別に失敗した場合は接続先を変更せず原因を調べる。テスト用の行はロールバックするが、自動採番は進むことがある。今回のために起動した場合のみ、リポジトリ直下で次を実行する。

```powershell
docker --context desktop-linux compose -f compose.test.yaml -p atlas-reading-test stop mysql
```

## QA-001 GitHub Actions

[QA ワークフロー](../.github/workflows/qa.yml)は main 宛てのPRの作成・再オープン・更新と main への push で動く。PR作成前の作業ブランチへの push だけでは起動しない。PR更新時には同じPRの古い実行を取り消す。

Windows 2025、Python 3.12、Node.js 24 を使う。requirements.txt と package-lock.json から依存を導入し、通常モードの一括検証を実行する。MySQL統合4件はローカル専用。Docker、接続設定、実データ、追加のシークレットは不要。リポジトリの読み取りだけを許可し、チェックアウト時の認証情報を残さない。公式ActionsはリリースのコミットIDに固定した。

1. PR の Checks で QA のジョブを開く。依存導入、バックエンドテスト、lint、ビルドの成功を確認する。
2. 失敗した場合は最初に失敗したステップを確認し、ローカルの通常モードで再現する。設定を変更する場合は actionlint で構文も確認する。
3. マージ後、Actions の QA で main の対象コミットの成功を確認する。ブランチ保護や必須チェックの設定変更は含まない。
