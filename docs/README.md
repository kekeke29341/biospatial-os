# ドキュメント

| ファイル | 内容 |
|---|---|
| [architecture.md](architecture.md) | パッケージ構成、データフロー、バックエンドの差し替え契約、学習ループ |
| [ros2-interface.md](ros2-interface.md) | ROS 2 への移植を前提にしたトピック・メッセージ・TF・時刻同期の設計契約（未実装） |
| [isaac-integration.md](isaac-integration.md) | Isaac Sim バックエンドの契約と検証結果 |
| [mujoco-integration.md](mujoco-integration.md) | MuJoCo 4 の器具ツインと参照実験室 |
| [mobile-manipulation.md](mobile-manipulation.md) | 部屋スケールのモバイルマニピュレーションとナビゲーション |
| [autonomous-experiment.md](autonomous-experiment.md) | 無人実験の事前検証・実行・再開・判定（シミュレーション機器） |
| [iiv-bench.md](iiv-bench.md) | 器具の物理で成否を裁定するベンチ（ローター釣り合い） |
| [lab-placement-bench.md](lab-placement-bench.md) | 配置ルールの CPU ベンチ |
| [findings.md](findings.md) | 知覚・把持の失敗を計測して直した記録 |

## 公開版について

このリポジトリは個人研究リポジトリの公開サブセットです。社内のベンチマーク生ログ（`docs/benchmarks/`）、実験計画・調査メモ（`docs/wetlab/` など）、一部の作業メモや社内スクリプトは含めていません。技術文書中のそれらのパスは内部記録への参照です。

`datasets/biospatial-labware/references/`（Wikimedia Commons の参照写真）と、その収集スクリプトも公開版には含めていません。カタログのジオメトリはすべて公開寸法から生成した自作のパラメトリックメッシュです。
