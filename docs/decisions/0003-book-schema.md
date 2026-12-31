# BOOK-001　作品・版・所有物の物理設計案

Phase 3.1 の初回設計レビュー完了。[要件 Q6〜18](../requirements.md) と [概念モデル](../data-model.md) を具体化する。現行の [API](../design.md) と8表は未変更。今回の判断対象は保存単位、既存IDの扱い、最初の移行範囲。

## 操作から決める保存単位

| 操作 | 作品 books | 版 book_editions | 所有物 book_copies |
|---|---:|---:|---:|
| 読みたい『遠い灯台』を書名だけで登録 | 1 | 0 | 0 |
| 文庫版の出版社を補完 | 1 | 1 | 0 |
| 文庫版を2冊、別々の場所に保管 | 1 | 1 | 2 |
| 電子版も候補として登録 | 1 | 2 | 2 |

本棚の基本単位は作品。上の最終状態でも一覧は1件。詳細で版ごとの所有物を展開する。版を特定できないメモは作品に残し、最初に追加した版に自動で結び付けない。

## 既存の書籍IDを作品IDとして維持する

現行の [books](../../database/DDL/tables/books.sql) を作品として拡張する。別の works 表へ全件を移す案は旧列の整理が容易だが、メモ・テーマ・著者の参照を一斉に付け替える必要がある。今回は既存IDを維持し、同名・同じISBNでも自動統合しない。旧IDと作品IDは同値。直接付けた book_themes とメモ由来の note_themes は別々に保つ。

## 最初の移行単位

MySQL 8.4、InnoDB、utf8mb4_general_ci。新表の id は BIGINT UNSIGNED AUTO_INCREMENT 主キー、参照IDも BIGINT UNSIGNED。各表に user_id は必須。新表の created_at、updated_at は既存と同じ DATETIME の自動設定とする。下記で必須とした列以外の業務項目は NULL 可。空文字は任意項目の未入力として扱う。

| 表 | 項目と制約 | 索引と参照 |
|---|---|---|
| books | 既存 title VARCHAR(300) 必須、前後の空白除去後1〜300文字。original_title VARCHAR(300) を追加 | 既存の (user_id,title) を維持。UNIQUE (user_id,id) を追加 |
| book_editions | book_id 必須。title、subtitle 各 VARCHAR(300)、publisher VARCHAR(255)、language VARCHAR(20)、format VARCHAR(40)、page_count INT UNSIGNED、summary TEXT、cover_key VARCHAR(255) | (user_id,book_id) → books(user_id,id)。UNIQUE (user_id,id)。同じ作品に複数版を許可 |
| 同上 | isbn VARCHAR(20) に原表記、isbn_normalized VARCHAR(13) に検証済み検索値。published_year SMALLINT UNSIGNED、published_month、published_day は TINYINT UNSIGNED | 非一意索引 (user_id,isbn_normalized)。ISBN が未検証なら検索値は NULL |
| 同上 | 旧形式との対応を示す legacy_book_id。移行時または旧形式の登録時に作った版だけに book_id と同じ値を入れる | UNIQUE (user_id,legacy_book_id)。CHECK で NULL または book_id と一致。再移行時の重複を防ぐ |
| book_copies | edition_id 必須。holding_status VARCHAR(20) 必須、owned・borrowed・sold・returned のいずれか。purchased_on DATE、storage_location VARCHAR(255) | (user_id,edition_id) → book_editions(user_id,id)。同じ版の複数所有を許可 |

- 新規の複合外部キーは明示的に ON DELETE RESTRICT。所有者の異なる親への登録をDBでも拒否する。APIではサーバーが所有者を決定し、関連先を同じ user_id で検索する。既存の users からの削除連鎖も隔離テストで確認し、利用者の物理削除は提供しない。
- 版の書名が NULL なら作品名を表示。版固有項目が一つもない新規登録では版を作らない。所有物は利用者が明示したときだけ作る。取得方法や購入日は推定しない。保有状態の履歴化と読書回は別の変更で扱う。
- ページ数は正数。年月日は全て不明、年、年月、年月日の4通り。年は1〜9999、月は1〜12、日は1〜31。上位項目の欠落と範囲外は CHECK で拒否し、閏日などの実在性は API と移行処理で確認する。年だけの入力に1月1日を補わない。
- 書影は管理用キーだけを保持する案。外部取得、ファイル保管、添付の復元確認は後続。ISBN は候補提示の手掛かりとし、チェック桁エラーでも旧原文を失わない。

## 14項目の配置と後続の変更

| 保存先 | Q6 の登録項目 |
|---|---|
| 作品 | 書名、原書名 |
| 作品との関連 | 複数著者、カテゴリ |
| 版 | 副題、出版社、出版年月日、ISBN、言語、ページ数、表紙、概要、形式 |
| 版との関連 | 翻訳者 |

次の移行単位で contributors(id,user_id,name)、book_authorships(user_id,book_id,contributor_id,position)、edition_translators(user_id,edition_id,contributor_id,position) を追加する案。各関連は所有者と両端のIDを複合主キーにし、両端へ所有者込みの外部キーを張る。氏名は非一意。旧 authors は利用者ごとに旧著者IDとの対応を保存し、参照のない著者は割り当てを保留。旧 book_authors の順序は不明なので position は NULL。翻訳者を推測しない。

カテゴリは categories(id,user_id,parent_id,name) と book_categories(user_id,book_id,category_id) で階層・複数所属に対応する案。親の所有者を照合し、循環を拒否する。旧 category は1つの文字列として保ち、区切り文字で自動分割しない。これらの表は初回の2表追加に含めない。

## API と画面の移行順序

1. 既存 GET /books は作品ごとに1行。POST /books の書名だけの登録と成功時200、既存の環境ヘッダーを維持する。旧形式で副題・ISBN・言語・出版年を受ける場合は作品と対応する版を同一トランザクションで保存する。未入力時には空の版を作らない。
2. 詳細取得は GET /books/{book_id} で editions と各 copies を返す案。追加は POST /books/{book_id}/editions と POST /books/{book_id}/editions/{edition_id}/copies。作成成功201、他所有者・親子不一致404、入力不正422、競合409。所有者IDを入力から採用しない。
3. 旧クライアント用の単一の版情報は移行元または旧形式で登録した対応版から取得する。その版に限り旧列へ同時反映し、照合する。対応版のない作品で複数版から任意の1件を選ばない。新画面移行後の旧列撤去は別途判断する。
4. 既存 notes.book_id と location、本文、日時は維持。版指定・複数出典は後続のメモ設計で扱う。編集、アーカイブ、ごみ箱、復元は BOOK-002・003。今回の設計では物理削除を追加しない。

## 隔離環境での移行リハーサル

1. 専用テスト環境で架空データを準備し、スキーマ、所有者別件数、旧ID、メモ本文・位置・日時、著者・直接テーマ・メモテーマの関連集合を記録する。空の書名、年0、所有者不一致などは黙って補正せず、切り替えを保留する。
2. [現行バックアップ処理](../../backend/backup_drill.py) は8表・外部キー10本を前提とする。移行元の復元を確認し、新旧の構成別に表・外部キーと照合方法を定義する。新表を除外したまま成功扱いにしない。
3. 空の隔離先に旧構成を復元し、追加DDLを適用する。旧 subtitle、isbn、language、published_year のいずれかに値がある作品にだけ版を1件作る。既存の対応版と内容が違えば停止する。旧列、旧関連、元のバックアップは保持する。
4. 同じ移行を再実行して増分0件を確認する。失敗時は切り替えず、保存した旧構成から別の空の隔離先へ再構築する。DDLのロールバックに依存しない。
5. 新構成でも暗号化保存し、別の隔離先に復元する。旧8表の記録、新2表の値・関連、テーマ別のメモID集合を比較する。照合とAPI回帰テストが通るまで開発先へ適用しない。

## 受け入れ例

| 入力・操作 | 期待値 |
|---|---|
| 書名だけ、空白だけ、300文字、301文字 | 順に作品のみ成功、拒否、成功、拒否 |
| 旧3作品のうち1件は書名のみ、2件は同名・同ISBNで出版年のみ判明 | 移行後3作品・2版・所有物0件。年月日の月日が NULL。再実行で同数 |
| 版の保存失敗、他所有者の版に所有物を追加 | 前者は作品も取り消す。後者はAPIとDBの両方で拒否 |
| 2版・所有物2点の作品に複数テーマのメモ、別に独立メモ | 一覧の作品・メモが重複せず、テーマ横断結果と独立メモが残る |
| 新構成を復元して版と所有物を再取得 | ID、全項目、親子関係と所有者が一致。旧形式の復元も引き続き成功 |
