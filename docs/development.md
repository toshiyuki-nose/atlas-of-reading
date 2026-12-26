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

## 既存 MySQL の読み取り確認

上記のテスト API を停止してからターミナル 1 の backend で次を実行する。既存の .env を使う。接続先はローカルの atlas_of_reading、アプリ用アカウントは atlas_app、登録には users.id=1 が必要。

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

既存DBは初期版として保存する。書き込みを防ぐ仕組みはないため、登録操作には必ず上記の隔離環境を使う。実蔵書の登録開始条件は [ロードマップ](roadmap.md) を参照。画面は同じ URL を使う。**この構成での保存操作は既存 MySQL に書き込む。** 読み取り確認には [health](http://127.0.0.1:5173/api/health) と画面の一覧を使う。認証未実装のためローカル利用に限定する。
