# ENV-001 第8段階　Windows版MySQLの棚卸し

**判定は保全継続。** PR #4（e449df1）取り込み後、2026-12-30 にアプリ用アカウントから確認した。削除、権限変更、サービス停止は行っていない。以下は旧DBに限った結果で、別の環境や後日の状態を保証しない。

## 確認方法

Windows の MySQL92 サービスと待受プロセスの親子関係を確認した。ループバックの3306番に限定し、接続後にホスト名、ポート、DB名、現在のアカウントを照合した。読み取り専用トランザクションでメタデータと件数を調べ、最後にロールバックした。本文や認証データは収集していない。

## 8-1 アプリ権限での確認結果

MySQL 9.2.0 の `atlas_of_reading`。全8表が InnoDB、照合順序は utf8mb4_general_ci。

| 区分 | 表と行数 |
|---|---|
| 利用者・著者 | users 1、authors 1 |
| 書籍・テーマ・メモ | books 2、themes 2、notes 2 |
| 関連 | book_authors 1、book_themes 0、note_themes 2 |

- 合計11行。第4段階の記録と表別件数は一致する。今回は値の再比較を行っていない。
- 主キー8、一意制約3、索引18（主キー等を含む）、外部キー10。削除規則は CASCADE 9、SET NULL 1。6種類の関連チェックで孤立・所有者不整合は0件。
- 見える範囲でビュー、トリガー、イベント、ルーチンは各0件。他スキーマとの外部キー・ビュー参照は双方向とも0件。調査接続前の3306番の確立済みTCP接続は0件。定期ジョブや停止中のクライアントの有無は不明。
- `atlas_app` の対象DB権限は SELECT、INSERT、UPDATE、DELETE。付与権限なし。有効ロールなし。他DBへの明示的なスキーマ権限、表・列単位の権限は可視範囲で0件。
- README の `atlas_admin` と `atlas_ro` は設計上の候補。この段階で未確認だった存在・接続元・権限は、次の8-2で確認した。アプリ外の利用状況は引き続き確認が必要。
- 現行の [FastAPI接続処理](../../backend/app/db.py) は開発用・テスト用のDocker MySQLとメモリ内SQLiteだけを選択する。旧DBの接続設定はローカルに残している。外部のツールや他プロジェクトの設定は調査していない。

## 8-2 管理者による追加調査

オーナーが Windows PowerShell 5.1 から実行し、開始・終了とも VERIFIED。8-1 の可視範囲を補った。

| localhost 限定のユーザー | 対象DBに対する直接権限 |
|---|---|
| atlas_admin | SELECT、INSERT、UPDATE、DELETE、CREATE、ALTER、DROP、INDEX、REFERENCES |
| atlas_app | SELECT、INSERT、UPDATE、DELETE |
| atlas_ro | SELECT |

- 3アカウントともロックなし、再付与不可。グローバルは USAGE のみ。各1件のDB権限パターン。別パターン、動的権限、ロール、代理権限は検出されなかった。他ユーザーの対象DB・表・列・ルーチンへの直接付与は集計上0件。
- 基本表8件。外部キー、ビュー、ビューからのルーチン参照はスキーマ間の両方向で0件。関連セッションは調査時0件。定義者・定義本文の集計は行の出力なし。停止中の外部ツールや定期処理は別途確認する。
- partial_revokes=0 で対象3行の下線は未エスケープ。別のDB名にも一致し得る。アプリ権限でスキーマ名の一致件数のみ追加確認し、対象1件、対象外0件。管理者実行後に other_schema_name_matches を追加したため、管理者視点の同集計は次回再確認する。設定・権限は変更していない。

### 実行手順

[確認スクリプト](../../database/Inspect-AtlasMySQL.ps1) はこのPCの MySQL 9.2 用。Windows PowerShell 5.1 または PowerShell 7 の対話端末でリポジトリ直下から実行する。Docker は不要。引数なしではサービス・待受プロセス・クライアントの照合だけを行う。

```powershell
.\database\Inspect-AtlasMySQL.ps1
.\database\Inspect-AtlasMySQL.ps1 -Run
```

- 既定の管理ユーザーは root。別の既存管理ユーザーなら2行目に `-AdminUser 管理ユーザー名` を追加する。アプリの権限を増やさない。パスワードは MySQL CLI のプロンプトだけに入力する。コマンド、チャット、ファイルには記入しない。
- ローカルの対象DBを明示し、TLS・再接続禁止・読み取り専用トランザクションを使用。現在のDB、ホスト、サーバー版、接続ユーザー、必要な直接付与権限が一致した場合のみ集計する。認証情報、他DB名、他のユーザー名、SQL本文や読書内容は出力しない。ファイルへの保存なし。
- 開始・終了の判定が両方 VERIFIED で、エラーがないことを確認する。INCOMPLETE、途中終了、権限不足、接続失敗時は未確認のまま保留する。ロール経由でしか権限がない場合も保守的に未確認となる。VERIFIED は接続と調査条件の確認を示す。削除の承認は含まない。

| 出力 | 判定のポイント |
|---|---|
| atlas_user / host_scope | 同じユーザー名でも接続元ごとに別アカウント。wildcard、other、同名複数は個別判断 |
| grant_scope / PRIVILEGE_TYPE / IS_GRANTABLE | 直接付与の一覧。global の USAGE は権限なし。その他の広域権限や再付与可は要確認 |
| matching_db_patterns / other_db_patterns / unescaped_atlas_db_rows | DB権限のパターン。partial_revokes が無効の場合、未エスケープの下線は他DBにも一致する可能性がある |
| other_schema_name_matches | 対象名をパターンとしたときに一致する別スキーマ数。1以上なら依存を確認するまで保留 |
| roles_received / granted_as_role / default_roles / mandatory_roles_present / dynamic_grants / proxy_links | 1件以上ならその役割、継承権限、利用先を追加確認。ロールの再帰展開は対象外 |
| other_*_grants / routine_scope | 追加の利用者や別用途の可能性。対象外の名前は集計に含めない |
| fk_* / view_* / external_atlas_definers / external_text_hits | 外部参照、定義者、定義本文のスキーマ名一致。文字列一致は候補であり動的SQLや間接参照を網羅しない |
| unreadable_definitions / related_sessions | 読めない定義・利用中の接続は保留。performance_schema_enabled が0なら接続状況は判定しない |

空の結果セットはCLI上で省略されることがある。全項目に問題がなくても、アプリ外の定期処理・休止中の利用者は別途確認する。共有する場合は判定と対象3ユーザーの権限、上記の集計結果だけに限定する。エラーは番号のみでよい。

## 8-3 旧DB専用バックアップ（取得・読み戻し済み）

[Windows版専用ツール](../../backend/backup_windows.py)で、Git管理外の E ドライブ上のリポジトリ内 `.local/atlas-backups/windows-mysql/` に1世代を新規保存した。元DBのDDL・データ・権限は変更していない。テスト用の backup_drill.py とは別形式。

- Windows MySQL92 と待受プロセス、ローカル接続、TLS、DB、アカウントを照合し、読み取り専用の一貫したスナップショットを2回比較。DBと8表の CREATE 定義、主キー順の全11行、外部キー10件を確認した。アプリの users 表も全列を含むため、バックアップ自体を機密として扱う。
- Windows DPAPI の CurrentUser で暗号化したUTF-8 JSON。平文のダンプは作成しない。source.schema_ddl にDB定義、source.tables に依存順の各表の ddl・columns・count・rows を格納。値はMySQLテキストプロトコルの文字列または null。数値・年月・日時は列型に従い復元する。空文字とNULLは区別する。
- access は8-2のオーナー確認済みの3ユーザーの権限、接続元、ロック・再付与・ロールの状態とスコープの注意点。今回のライブ照合は atlas_app の対象DB権限のみ。MySQLサーバーのアカウントの認証ハッシュ・パスワードは含まない。再作成時は新しい資格情報を別途発行し、下線の適用範囲を再確認する。8-2の権限定義は固定のため将来の再取得時は再調査が必要。
- 別プロセスからの検証に成功。メモリ上で1バイト変更したコピーは復号を拒否した。復号には作成したWindowsユーザープロファイルが必要。Eドライブやユーザープロファイルの喪失への対策は未完了。

再取得が必要な場合のみ、8-2の最新結果とプログラム内の固定情報を照合し、リポジトリ直下で次を実行する。保存直後に暗号文のハッシュを取得し、復元時に照合できるようGit管理外の安全な場所に別途保管する。

```powershell
.\backend\.venv\Scripts\python.exe backend\backup_windows.py --create
if ($LASTEXITCODE -ne 0) { throw 'Archive failed' }
$file = Read-Host 'New archive filename'
Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path '.local\atlas-backups\windows-mysql' $file)
```

同じWindowsユーザーで暗号化ファイルの読み戻しを確認できる。ファイル名だけを入力する。DB接続は不要。

```powershell
$file = Read-Host '保存した legacy- で始まる .dpapi ファイル名'
.\backend\.venv\Scripts\python.exe backend\backup_windows.py --verify $file
```

## 8-4 隔離復元の結果

**テーブル定義・データの復元に成功。** 8-3の暗号文のSHA-256を取得時と照合し、Windows MySQL 9.2.0 から取得したデータを、手元にある固定イメージの Linux MySQL 8.4.13 で確認した。所要約55秒。同じWindowsアカウントからの検証で、別端末や9.2.0への完全復旧は未検証。

- [復元検証プログラム](../../backend/verify_windows_restore.py)は新規作成した一時コンテナの完全なIDだけを使用した。外部ネットワークとポート公開なし。MySQLはソケット接続のみ。データ・一時領域はtmpfs。ホストや既存ボリュームのマウントなし。Dockerログとバイナリログは無効。メモリ上限448 MiB、CPU上限0.75。使用後に一時コンテナの消去を確認した。
- DB名と既定照合順序を合わせて空のDBを作成し、サーバー側のDB定義と保存済み定義を比較した。保存した8表のDDLを適用し、外部キーを有効にして全11行をパラメーター化したINSERTで投入した。別接続から全列を主キー順に読み戻し、NULLと空文字を区別して照合した。DDL比較では既存の第6段階と同様に、同じ照合順序での冗長な文字セット表記だけを正規化した。
- 全8表の定義と全行が一致。外部キー10件、孤立参照・所有者不整合0件。暗号文の検証後のハッシュも不変。
- 権限情報は3ユーザーの記録と8-2の調査値を照合した。復元用の一時ユーザーだけを使い、元のアカウント作成・権限付与・認証・画面操作は実施していない。権限情報の自動適用は禁止。
- 検証終了時に開発用とテスト用の両方が停止。ほかに稼働中のコンテナがあるためDocker Desktopは停止していない。Windows側のMySQLには接続していない。

再検証は同じWindowsユーザーで行う。ローカルDocker Desktopの稼働と空きメモリ、対象ファイルと取得時に別途確認したハッシュを確認する。次の引数にはファイル名のみと取得時のSHA-256を指定する。ハッシュ不一致の場合は中止する。

```powershell
$file = Read-Host '8-3 archive filename'
$digest = Read-Host 'Original SHA-256'
.\backend\.venv\Scripts\python.exe backend\verify_windows_restore.py $file --sha256 $digest
```

強制中断した場合は表示された一時コンテナ名と実体を照合し、当該検証用のみに対処する。通常の開発・テスト・レビュー環境には投入しない。検証成功は削除承認を意味しない。

## クリーンアップの判断手順

1. **可視範囲を補う。** 所有者が管理権限を持つ既存のローカル接続で、対象スキーマの全オブジェクト、他スキーマからの参照、対象アカウントの定義者依存、ロール・共有権限を照合する。確認用にアプリへ権限を追加しない。認証情報や他用途のオブジェクト名は記録しない。
2. **利用先を確認する。** 対象を利用していた手動接続、エクスポート、定期処理の有無を所有者と確認する。依存があるものや用途不明のものは残す。
3. **元に戻せることを確かめる。** 第4段階のユーザー情報はダミー化済み。第6段階のテスト用バックアップは旧DB復旧には使えない。8-3、8-4で旧DBのテーブルとデータの隔離復元を確認済み。削除判断前に保持期間、復号環境の維持、アカウント再作成と権限の復旧手順を確認する。実データを開発・テスト・レビューに持ち込まない。
4. **対象別に判断する。** スキーマと各アカウントは別々に扱う。作業直前の再確認で差分があれば中断し、対象、影響、復旧方法を示して所有者の明示承認を得る。現時点で承認済みの削除対象はない。

Windows版MySQL本体、共用管理者、他スキーマ、他プロジェクト、Dockerのデータ領域はクリーンアップ対象外。
