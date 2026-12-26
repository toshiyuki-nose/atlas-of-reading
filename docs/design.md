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
| /health | status が ok。DB 接続は別途確認 | なし |
| /books | items に書籍一覧 | title 必須。200 で作成した書籍 |
| /themes | items にテーマ一覧 | name 必須、description 任意。200 で作成したテーマ |
| /notes | items にメモと book_title | content 必須、book_id、location、title、theme_ids は任意。201 で themes 付きメモ |
| /themes/{id}/notes | theme と items。対象外なら 404 | なし |

一覧のメモには themes が含まれない。画面はテーマ選択時に専用 API で読み直す。取得中、空、失敗を区別し、古い応答で選択結果を上書きしない。登録失敗時は入力を保持する。通信断では保存結果が不明なため自動再送しない。
