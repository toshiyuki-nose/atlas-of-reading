# Atlas of Reading 開発ガイド

このリポジトリ全体に適用する。作業前に README.md、docs/design.md、docs/plan.md と対象コードを確認する。

## 作業境界

- 最初と最後に `git status --short --branch` を確認し、既存差分を保護する。reset、clean、既存変更の巻き戻しは禁止。
- 変更はこのリポジトリ内に限定する。ステージング、commit、push、GitHub 更新は所有者がレビュー後に行う。
- 他のプロジェクトや常駐サービス、グローバル設定に触れない。ポート競合時は既存プロセスを停止しない。検証用に自分で起動したものだけ終了する。
- .env、接続文字列、個人の読書データを表示・記録・送信しない。クライアントや VITE_* に秘密を渡さない。例外や SQL を HTTP 応答に含めない。
- 既存 MySQL は対象がローカルの atlas_of_reading であることを確認し、検証は読み取り限定。実データ変更、DDL 実行、権限変更は事前に所有者の明示承認を得る。登録テストは隔離した DB を使う。

## 実装と検証

- 既存の FastAPI、SQLAlchemy、MySQL、React、Vite を維持する。SQL は値をバインドし、関連先も user_id の範囲を検査する。メモとテーマの登録は同じトランザクションで行う。
- backend/.venv と frontend のローカル依存を使う。手順は docs/development.md を参照。API 変更時は契約とテスト、画面変更時は lint、build、主要操作を確認する。
- 最後に `git diff --check` と未追跡ファイルを確認し、変更点、テスト結果、未確認事項を日本語で報告する。
