# ドキュメント

| ファイル | 内容 |
|---|---|
| [architecture.md](architecture.md) | パッケージ構成、データフロー、バックエンドの差し替え契約、学習ループ |
| [ros2-interface.md](ros2-interface.md) | ROS 2 への移植を前提にしたトピック・メッセージ・TF・時刻同期の設計契約（ROS 2 ランタイムは未実装。インプロセス相当は `bus/` と `streams/` に実装） |
| [isaac-integration.md](isaac-integration.md) | Isaac Sim バックエンドの契約と検証結果 |
| [mujoco-integration.md](mujoco-integration.md) | MuJoCo 4 の器具ツインと参照実験室 |
| [mobile-manipulation.md](mobile-manipulation.md) | 部屋スケールのモバイルマニピュレーションとナビゲーション |
| [autonomous-experiment.md](autonomous-experiment.md) | 無人実験の事前検証・実行・再開・判定（シミュレーション機器） |
| [iiv-bench.md](iiv-bench.md) | 器具の物理で成否を裁定するベンチ（ローター釣り合い） |
| [lab-placement-bench.md](lab-placement-bench.md) | 配置ルールの CPU ベンチ |
| [findings.md](findings.md) | 知覚・把持の失敗を計測して直した記録 |
| [pubsub-bus.md](pubsub-bus.md) | インプロセス Pub/Sub バス（QoS、TF ブリッジ、収録・再生）の設計と計測 |
| [multi-sensor-sync.md](multi-sensor-sync.md) | 複数センサーの時刻同期・最新スナップショット・JSONL 収録の設計と計測 |
| [benchmarks/pose-synthetic.md](benchmarks/pose-synthetic.md) | 合成点群での 6DoF 姿勢推定（PCA・高さ補正 PCA・モデル ICP、遮蔽の影響） |
| [benchmarks/behavior-cloning.md](benchmarks/behavior-cloning.md) | 模倣学習の比較（線形 vs MLP、1 ステップ誤差と閉ループ成功率） |
| [benchmarks/vla-policy.md](benchmarks/vla-policy.md) | VLA 参照実装（画像＋言語指示→行動、注意による位置推定、反事実とアブレーション） |

## 公開版について

このリポジトリは個人研究リポジトリの公開サブセットです。非公開の過去ベンチマーク生ログや実験計画・調査メモ（`docs/wetlab/` など）、一部の作業メモや非公開スクリプトは含めていません。技術文書中に残る `docs/benchmarks/2026-*`、`docs/prior-research/`、`docs/wetlab/`、`docs/roadmap-90d.md`、`docs/pipette-fidelity.md` などのパスは非公開記録への参照で、公開版には存在しません。

一方、この公開版で新たに実装した機能のベンチマーク（`docs/benchmarks/pose-synthetic.*`、`behavior-cloning.*`、`vla-policy.*`、`bus.json`、`stream-sync.json`）は、誰でもコマンドで再現できる小さい成果物として同梱しています。`docs/benchmarks/2026-*` などの古いパスは非公開記録への参照で、公開版には含まれていません。

`datasets/biospatial-labware/references/`（Wikimedia Commons の参照写真）と、その収集スクリプトも公開版には含めていません。カタログのジオメトリはすべて公開寸法から生成した自作のパラメトリックメッシュです。
