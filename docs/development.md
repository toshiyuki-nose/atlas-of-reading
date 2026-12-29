# ローカル起動と確認

Windows PowerShell でリポジトリ直下から実行する。既存の backend/.venv と frontend/node_modules を使用する。初回のみ README の Python セットアップと frontend での `npm.cmd ci` が必要。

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

## ENV-001 専用MySQLの再起動（PowerShell 7、リポジトリ直下）

現在のPCには停止済みのテストコンテナが1件ある。Docker Desktopの起動が他の作業に影響しないことを確認し、desktop-linux がローカルを指すこと、13307 が未使用であることを確認する。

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

### 新規環境のみ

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
