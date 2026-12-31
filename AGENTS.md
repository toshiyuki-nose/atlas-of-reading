# Atlas of Reading 開発ガイド

このリポジトリ全体に適用する。作業前に README.md、docs/README.md、docs/design.md、docs/plan.md、docs/security.md と対象コードを確認する。

## 作業境界

- 最初と最後に `git status --short --branch` を確認し、既存差分を保護する。reset、clean、既存変更の巻き戻しは禁止。
- 変更はこのリポジトリ内に限定する。ステージング、commit、push、GitHub 更新は所有者がレビュー後に行う。
- 他のプロジェクトや常駐サービス、グローバル設定に触れない。ポート競合時は既存プロセスを停止しない。検証用に自分で起動したものだけ終了する。
- .env、接続文字列、個人の読書データを表示・記録・送信しない。クライアントや VITE_* に秘密を渡さない。例外や SQL を HTTP 応答に含めない。
- 既存 MySQL は対象がローカルの atlas_of_reading であることを確認し、検証は読み取り限定。既存・実利用環境のデータ変更、DDL 実行、権限変更は事前に所有者の明示承認を得る。登録テストは隔離した DB を使う。

## 担当範囲（Q70〜74）

- Codex は資料作成、実装、テスト作成・実行、隔離環境の起動・停止、ブラウザ確認、コードレビュー、セキュリティ確認、進捗更新を行える。
- DB 設計、DDL・移行ファイル作成は可能。移行の適用は接続先を確認できた専用の隔離テスト DB に限る。実データを持ち込まない。
- 対象プロジェクト内の依存ライブラリ追加と機能別作業ブランチの作成は可能。候補リストだけで一括導入しない。システム全体の変更や他プロジェクトへの影響を伴う場合は別途判断する。
- 小さな機能ごとにブランチを分ける。ステージング、commit、push、PR 作成、main へのマージは所有者が行う。Codex は確認結果と推奨コマンドを提示する。
- 通常は簡潔に、重要な設計判断は理由と代替案も説明する。docs/backlog.md と docs/plan.md で進捗を管理し、各フェーズの学習資料を docs/learning/ に残す。

## 実装と検証

- Phase 2 以降、MySQL に関わる設計・実装・レビューでは [MySQL Engineering Policy](docs/architecture.md#mysql-engineering-policy) を参照し、今回の変更に必要な観点だけを適用する。

- 既存の FastAPI、SQLAlchemy、MySQL、React、Vite を維持する。SQL は値をバインドし、関連先も user_id の範囲を検査する。メモとテーマの登録は同じトランザクションで行う。
- backend/.venv と frontend のローカル依存を使う。手順は docs/development.md を参照。API 変更時は契約とテスト、画面変更時は lint、build、主要操作を確認する。
- 最後に `git diff --check` と未追跡ファイルを確認し、変更点、テスト結果、未確認事項を日本語で報告する。
