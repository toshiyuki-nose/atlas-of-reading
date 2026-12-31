# Atlas of Reading 開発資料

初版の基準は c949c73。文書整備は PR #1 で完了。Phase 2.1 の NOTE-001 は操作レビュー完了。日程は固定せず、小さなPRごとにレビューする。

| 確認したいこと | 参照先 |
|---|---|
| 初版の評価と改善理由 | [MVPレビュー・Q1〜5](mvp-review.md) |
| 全体の希望範囲と決定事項 | [要件・Q6〜82](requirements.md) |
| 次の作業とテスト | [直近の計画](plan.md) |
| 項目別の優先度・完了条件 | [バックログ](backlog.md) |
| 開発順と実蔵書の登録開始条件 | [ロードマップ](roadmap.md) |
| 現在動いている機能と起動方法 | [現行設計](design.md)・[隔離レビュー手順](development.md) |
| 将来の設計と移行 | [アーキテクチャ](architecture.md)・[概念モデル](data-model.md) |
| Phase 3.1 の書籍管理 | [物理設計案](decisions/0003-book-schema.md)・[設計の考え方](learning/phase-3-1.md) |
| 作業権限、秘密、復元 | [開発ガイド](../AGENTS.md)・[保護方針](security.md) |
| 旧DBの保全と削除判断 | [Windows版MySQLの棚卸し](decisions/0002-windows-mysql-inventory.md) |
| 選定理由と学習 | [環境分離の判断記録](decisions/0001-environments.md)・[Phase 2.1 学習メモ](learning/phase-2-1.md) |

要望の変更は要件、進捗はバックログと計画、採用理由は decisions、検証で得た知見は learning に記録する。実装が変わった時点で現行設計・起動手順を更新する。
