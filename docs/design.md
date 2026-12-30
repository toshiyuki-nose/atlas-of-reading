# ローカル MVP の設計

目的は複数の本で得た気づきを共通のテーマから読み返すこと。個人用・認証なしで、API は user_id=1 固定。外部公開は対象外。

## データと責務

- MySQL の定義は database/DDL/tables/ を参照。users 配下の books と themes を登録し、notes に本文と任意の書籍・見出し・位置を記録する。
- notes と themes は note_themes で多対多。テーマからの検索はこの表を経由する。book_themes は書籍自体の分類用。authors、book_authors とともに今回の画面では扱わない。
- FastAPI の routers が所有者確認と SQL を担当する。メモ作成時はテーマ ID を重複排除し、参照先を検証してからメモと関連を一括保存する。
- React は相対 URL /api を使用する。開発時は Vite が先頭の /api を除いてループバックの FastAPI に中継する。CORS の許可範囲を広げずに接続できる。静的配信時にも同等の中継が必要。

## API 契約

| FastAPI | GET | POST の入力と成功応答 |
| --- | --- | --- |
| /health/db | 接続確認後に status と environment（mysql-dev、mysql-test、sqlite-review）を返す | 接続不可・未選択は503 |
| /health | status が ok。DB 接続は別途確認 | なし |
| /books | items に書籍一覧 | title 必須。200 で作成した書籍 |
| /themes | items にテーマ一覧 | name 必須、description 任意。200 で作成したテーマ |
| /notes | items にメモ、book_title、themes | content 必須、book_id、location、title、theme_ids は任意。201 で themes 付きメモ |
| /themes/{id}/notes | theme と全所属テーマ付きの items。対象外なら 404 | なし |

React は起動時に /health/db で環境を確認し、一覧と登録フォームに保存期間を表示する。全POSTは確認済みの環境名を X-Atlas-Environment ヘッダーに指定する。POSTで未指定、またはGET・POSTで指定値が起動環境と異なるときは412。環境が無効なら503。ヘッダーは誤操作防止用で、認証機能はない。

両方の一覧で各メモの themes は id と name の配列（名前順、同名はID順）。未分類は空配列で、画面では「未分類」と表示する。絞り込み時も他の所属テーマを残し、選択中のタグを濃い緑で表示する。タグは表示専用で、絞り込みはテーマ欄から行う。

画面はテーマ選択時に専用 API で読み直す。取得中、空、失敗を区別し、古い応答で選択結果を上書きしない。登録失敗時は入力を保持する。通信断では保存結果が不明なため自動再送しない。
