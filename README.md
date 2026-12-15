# BioSpatial OS

実験室ロボットが「置けた」で終わらず、遠心機が実際に回せる状態かまで確かめるための、RGB-D 知覚・ロボット操作・シミュレーションの基盤です。

自然言語の指示と RGB-D カメラの画像からラボ器具の 6DoF 姿勢を推定し、把持 → 搬送 → 配置 → 検証 → 失敗時の再試行までを閉ループで実行します。既定のシミュレータは PyBullet、器具の物理は MuJoCo、任意のバックエンドとして Isaac Sim に対応しています。

> **このリポジトリは公開版です。** 個人の研究用リポジトリのうち、シミュレーション・知覚・動作計画・学習・監査・ラボ器具カタログを切り出して公開しています。実験計画や非公開のメモ、過去のベンチマーク生ログは含めていません。この公開版で新たに実装した小規模ベンチマークは `docs/benchmarks/` に同梱しています。
>
> **シミュレーションのみです。** 実機のロボットやカメラを駆動するドライバはまだありません。ROS 2 は「移植先としてのインターフェース設計」と、インプロセス実装の Pub/Sub バス・複数センサー同期までです。`rclpy` / DDS の実行ノードは実装していません（[docs/ros2-interface.md](docs/ros2-interface.md)）。

## できること

- **RGB-D 知覚**: カメラの `Frame`（RGB・深度・インスタンスマスク・view/proj 行列）から、マスク検出 → 深度補完 → 点群 → 外れ値除去 → 6DoF 姿勢推定（PCA → ICP 微調整）までを実行し、`LabwarePose` をフレームストアに発行する
- **閉ループ操作**: 指示を検証済みのタスクグラフに変換し、把持後の再知覚で持ち上がりを確認。失敗したら姿勢を再推定してリトライする（look-then-move でアームがカメラを遮らないよう退避）
- **3 つのシミュレーションバックエンド**: PyBullet（標準・学習用）、MuJoCo（ピペット・遠心機・プレス治具の物理ツイン）、Isaac Sim（任意。Lula-IK とカメラ注釈）
- **モバイルマニピュレーション**: 18 m × 14 m の実験室を占有格子 → A* → ドッキング → ホロノミックな pure pursuit で移動し、搭載カメラで対象を探して搬送する
- **継続学習のループ**: 監査ログ JSONL をエピソードに変換 → 失敗タグ付け → レジストリ → 表形式ポリシーの学習 → ゲートで評価・昇格。Gymnasium アダプタと模倣学習（教師は既存の IK コントローラ、生徒は画像・関節角・手先位置・指示のみを見る）もある
- **Pub/Sub バスと複数センサー同期**: インプロセスの Publisher/Subscriber バス（`biospatial_os/bus/`、`QoSProfile(reliability, durability, history)` のうち `durability` と `history` を実装。`reliability` はメタデータのみでロスは模擬しない）、`transient_local` の保持、姿勢メッセージから `TFTree` を更新するブリッジ、JSONL の収録・再生。`biospatial_os/streams/` に、先頭がスロップ内なら即出力する貪欲法の `ApproximateTimeSynchronizer` と制御ループ向けの `LatestCache`
- **模倣学習と比較実験**: 線形と MLP の Behavior Cloning を同じ専門家デモで学習し、閉ループ成功率で比較（2 リンク到達タスクでシード 0 は線形 18.5% → MLP 94.5%、10 シード平均 23.9% → 93.9%。生徒は専門家と同じ完全状態を見る）
- **VLA 参照実装**: 16 × 16 の卓上画像・3 トークンの言語指示・手先位置を入力に、パッチへの注意で指示色の位置を推定して行動する NumPy ポリシー。シーンを学習と分離した評価で、未見の（動詞, 色）ペアの閉ループ成功率 99.4%（10 シード・95% CI 98.7〜99.7%）、注意位置一致 100%、言語なし学習 21.7%。このタスクでは正解は色トークンだけで決まり、動詞・名詞は distractor（[docs/benchmarks/vla-policy.md](docs/benchmarks/vla-policy.md)）
- **監査と再現性**: すべてのイベントを SHA-256 のハッシュチェーンで追記専用ログに残し、途中改ざんを検出する。テストで回帰を防ぐ

## 検証結果

### 公開版で再現できる計測

| 項目 | 結果 | 記録・再現 |
|---|---|---|
| VLA（合成卓上、シーン分離、10 シード） | 未見ペア閉ループ成功率 99.4% [95% CI 98.7〜99.7%]、学習ペア 99.9%、言語なし学習 21.7%、注意位置一致 100% | [docs/benchmarks/vla-policy.md](docs/benchmarks/vla-policy.md) |
| 模倣学習（2 リンク到達、10 シード） | 閉ループ成功率 線形 平均 0.239 → MLP 平均 0.939（シード 0 は 0.185 → 0.945） | [docs/benchmarks/behavior-cloning.md](docs/benchmarks/behavior-cloning.md) |
| 6DoF 姿勢推定（合成点群、30 試行） | Z 補正なし PCA 0.00（基準点の Z バイアス）、高さ補正 PCA 1.00、モデル ICP 0.87（遮蔽なし）。遮蔽あり 0.20 / 0.27 | [docs/benchmarks/pose-synthetic.md](docs/benchmarks/pose-synthetic.md) |
| Pub/Sub バス | 20,000 件 × 2 購読者を 32.3 ms で配信（124 万配信/秒） | [docs/pubsub-bus.md](docs/pubsub-bus.md)、[docs/benchmarks/bus.json](docs/benchmarks/bus.json) |
| 複数センサー同期 | 3 × 30 Hz で平均スパン 0.50 ms、出力 579 組、JSONL 再生一致 | [docs/multi-sensor-sync.md](docs/multi-sensor-sync.md)、[docs/benchmarks/stream-sync.json](docs/benchmarks/stream-sync.json) |

### 非公開環境で計測した参考値（生ログは公開版に含まない）

以下は元の非公開リポジトリで計測した記録で、公開版のコードと同梱データだけでは再現できません。数値の裏付けとなる生ログ・集計ファイルは公開版にありません。

| 項目 | 記録 | 公開版での状態 |
|---|---|---|
| PyBullet、ランダム化レイアウト＋深度ノイズ | 2026-09 の元記録では 2,080 エピソード失敗 0、最初の推定の XY 誤差中央値 1.9 mm、最終配置 7.8 mm（[docs/findings.md](docs/findings.md) §10）。Z は既知高さで固定する姿勢推定のため Z 誤差 0.2 mm。直近の WP0 再測（§14、n=200）は med XY 4.54 mm、Wilson 95% [0.981, 1.000] で、§10 の 1.9 mm とは条件が異なる。§13 の C2 数値は INVALID | 生ログなし。PyBullet slow テストは Linux/WSL で実行可能 |
| Isaac Sim 6.0.1 / RTX 4090 | 20/20 成功、姿勢誤差 1.75 mm XY、約 8 秒/エピソード（[docs/isaac-integration.md](docs/isaac-integration.md) の散文記録のみ） | RTX 4090 と Isaac Sim 環境が必要。公開版では未再現 |
| モバイルマニピュレーション（18 m × 14 m） | 探索 → ドッキング → 把持 → 搬送 → 配置（[docs/mobile-manipulation.md](docs/mobile-manipulation.md)） | PyBullet が必要。slow テストとして `test_mobile_manipulation.py` に一部あり |
| 器具ルール（IIV-Bench） | 姿勢許容を満たしてもローターの残不平衡で失敗する例を定量化（[docs/iiv-bench.md](docs/iiv-bench.md)）。数値は非公開の `experiments/results/*.jsonl` に依存 | `run_iiv_bench.py` は入力データ未同梱のため実行不可。ルール実装とテストのみ公開 |

数値はすべてシミュレーション上のもので、実機検証は未実施です。

## フィジカルAI関連の実装と計測（証拠マップ）

| 領域 | このリポジトリの実装 | 計測・検証 | 詳細 |
|---|---|---|---|
| VLA（Vision-Language-Action） | `biospatial_os/learning/vla.py`: パッチ視覚エンコーダ・言語エンコーダ・注意による位置推定・行動ヘッド。手書き逆伝播と数値勾配チェック | シーン分離・10 シードで未見（動詞, 色）ペアの閉ループ成功率 0.994（95% CI 0.987〜0.997）、学習ペア 0.999、注意位置一致 1.000、言語なし学習 0.217、平坦化 MLP 0.210。正解は色トークンのみで決まり動詞・名詞は distractor | [docs/benchmarks/vla-policy.md](docs/benchmarks/vla-policy.md) |
| 模倣学習（Behavior Cloning） | `biospatial_os/learning/behavior_cloning.py`: リッジ回帰の線形クローンと 2 隠れ層 MLP クローン、パラメータの JSON 保存 | 2 リンク到達の閉ループ成功率 シード 0 で線形 0.185 → MLP 0.945、10 シード平均 0.239 → 0.939。1 ステップ RMSE 0.119 → 0.043。生徒は専門家と同じ完全状態を見る | [docs/benchmarks/behavior-cloning.md](docs/benchmarks/behavior-cloning.md) |
| 知覚（RGB-D → 6DoF 姿勢） | `biospatial_os/perception/`: 検出契約、深度補完、点群化、外れ値除去、PCA → ICP | 合成点群（30 試行）で高さ補正 PCA 1.00、モデル ICP 0.87（遮蔽なし）。Z 補正なし PCA は基準点の Z バイアスで 0.00。遮蔽あり 0.20 / 0.27 | [docs/benchmarks/pose-synthetic.md](docs/benchmarks/pose-synthetic.md) |
| ロボット通信・複数センサー同期 | `biospatial_os/bus/`, `biospatial_os/streams/`: Pub/Sub（durability・history 実装、reliability はメタデータ）、TF ブリッジ、貪欲法の `ApproximateTimeSynchronizer`、`LatestCache`、JSONL 収録・再生 | 20,000 件を 2 購読者へ 32.3 ms（124 万配信/秒）、3 × 30 Hz で平均スパン 0.50 ms | [docs/pubsub-bus.md](docs/pubsub-bus.md)、[docs/multi-sensor-sync.md](docs/multi-sensor-sync.md) |
| ロボットアームの運動学・IK・計画 | 別リポジトリ [robot_arms](https://github.com/kekeke29341/robot_arms): 実機プロトコル、順運動学・解析ヤコビアン・DLS IK、軌道計画、ハッシュチェーン付きセッション再生 | 80 目標で IK 残差中央値 0.058 mm、成功率 1.00（IK 許容値 0.1 mm と同じ閾値での自己整合。実機精度ではない）。速度を 5% ずらすと中央値 18.98 mm | [robot_arms](https://github.com/kekeke29341/robot_arms) |
| 強化学習（DQN / Double DQN） | 別リポジトリ [DQN_surgery_operation](https://github.com/kekeke29341/DQN_surgery_operation): 2 リンク平面アーム到達の環境、リプレイ・ターゲットネットワーク・Huber 損失の NumPy 実装、学習済みモデル保存 | 3 シード比較でランダム 0.200、モデルベース貪欲 0.820、DQN 0.783、Double DQN 0.767（差はシードばらつき内） | [DQN_surgery_operation](https://github.com/kekeke29341/DQN_surgery_operation) |
| シミュレーション | PyBullet（標準）、MuJoCo（器具物理）、Isaac Sim（契約実装）、`biospatial_os/interfaces/` のバックエンド非依存契約 | 公開版で再現できるのは合成ベンチと非 PyBullet テスト。PyBullet/Isaac の数値は非公開環境の参考値（上表） | [docs/architecture.md](docs/architecture.md) |

## クイックスタート

Python 3.10 以降を想定しています（この公開版は Python 3.12 で検証）。PyBullet を含むシミュレーション環境は Linux / WSL / macOS を推奨します。Windows ネイティブの Python 3.12 では PyBullet のホイールが無い場合があり、その場合は WSL か MSVC でのビルドが必要です。

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt

# PyBullet なしで動くユニットテスト（PyBullet を使う 7 ファイルは skip される）
pytest -q -m "not slow"

# 公開版で再現できるベンチマーク
python experiments/bench_vla.py --seed 0 --extra-seeds 1 2
python experiments/bench_behavior_cloning.py --seed 0
python experiments/bench_pose_synthetic.py --trials 30 --seed 0
python experiments/bench_bus.py --json docs/benchmarks/bus.json
python experiments/bench_stream_sync.py --json docs/benchmarks/stream-sync.json
```

PyBullet を使うテスト・デモ・運動学ベンチを動かす場合は、追加の依存を入れます。

```bash
pip install -r requirements-sim.txt

# PyBullet を含むテスト（slow を除く）
pytest -q -m "not slow"
pytest -q -m slow tests/test_mobile_manipulation.py

# 指示 → 知覚 → 把持 → 配置 → 検証（オフラインの指示パーサを使用）
python -m biospatial_os.app.run_demo --headless --no-claude

# 部屋スケールのモバイル操作
python -m biospatial_os.app.run_mobile_demo --headless --no-claude

# 継続学習サイクル（収集 → 登録 → 学習 → 評価 → 昇格）
python experiments/run_learning_cycle.py --domain both
```

`run_iiv_bench.py` は非公開の `experiments/results/*.jsonl` を入力に取るため、公開版では実行できません。`ANTHROPIC_API_KEY` を設定すると、自然言語の指示を Claude でタスクグラフに変換します。未設定でもキーワードベースのパーサで同じ形式のタスクグラフを生成します。

MuJoCo を使う実験は `requirements.txt` のコメントにあるとおり別途 `mujoco>=4.0` が必要です（`scripts/run_mujoco_wsl.sh` は WSL 用の補助スクリプト）。Isaac Sim は `docs/isaac-integration.md` の手順に従って専用 venv にインストールします。

## アーキテクチャ

```text
  指示（自然言語）
      │  protocol/  protocol.parser（Claude またはオフライン構文解析）
      ▼
  TaskGraph（schema 検証済みのステップとプリミティブ）
      │
      ▼
  Orchestrator / RecoveryAgent ──────────────┐  compliance/audit.py
      │                                      │  SHA-256 ハッシュチェーン監査ログ
      ├─ 知覚 perception/                    │
      │   Frame → 検出 → 深度補完 → 点群 → 6DoF 姿勢 → TFTree
      │                                      │
      ├─ 動作 motion/                        │
      │   IK による接近・把持・搬送・配置、衝突考慮プランナ
      │                                      │
      ├─ 移動 nav/                           │
      │   占有格子 → A* → ドッキング → pure pursuit → 歩行者回避
      │                                      │
      └─ シミュレータ                        │
          sim/（PyBullet）                     │
          sim_mujoco/（MuJoCo 器具ツイン）       │
          sim_isaac/（Isaac Sim）              │
                                             ▼
  learning/  監査ログ → エピソード → 失敗タグ → レジストリ → 学習 → ゲート判定
```

### パッケージ構成

| パス | 役割 |
|---|---|
| `biospatial_os/interfaces/` | バックエンド非依存の契約。`Frame`（RGB-D キャプチャ）、`LabwarePose` などのメッセージ、`TFTree`（`/tf` 相当の in-process ストア） |
| `biospatial_os/bus/` | インプロセスの Pub/Sub バス（QoS、エグゼキュータ）、`PosePublisher` / `TFTreeSubscriber`、JSONL 記録・再生 |
| `biospatial_os/streams/` | 複数ストリームの `ApproximateTimeSynchronizer`、`LatestCache`、ストリームの JSONL 収録・再生 |
| `biospatial_os/perception/` | 検出インターフェース、深度補完、点群処理、外れ値除去、PCA＋ICP による 6DoF 姿勢推定、ChArUco による評価用 GT |
| `biospatial_os/motion/` | PyBullet IK の把持・配置プリミティブ、Isaac 用 Lula-IK プランナ、サンプリング衝突プランナ |
| `biospatial_os/nav/` | 占有格子、A*、ドッキング候補、pure pursuit 制御、歩行者回避、モバイル作業セル |
| `biospatial_os/protocol/` | 自然言語 → タスクグラフのスキーマ、検証、パーサ |
| `biospatial_os/recovery/` | 把持・配置の検証とリトライ、複数観測の姿勢融合 |
| `biospatial_os/compliance/` | ハッシュチェーン監査ログ（鍵付き HMAC にも対応） |
| `biospatial_os/autolab/` | プロトコル実行、事前検証（プリフライト）、スケジュール、チェックポイント、再開、QC。機器はコマンド・状態・一時エラーの契約で抽象化し、実ドライバを差し替えられる |
| `biospatial_os/learning/` | 学習用環境、Gymnasium アダプタ、模倣学習、`behavior_cloning.py`（線形 / MLP の BC）、`vla.py`（注意ベースの VLA 参照実装）、レジストリ、ゲート付き学習サイクル、監査ログからの再学習 |
| `biospatial_os/sim/` | PyBullet の実験室、アーム、カメラ（真上・ハンドアイ）、ラボ器具、モバイルベース |
| `biospatial_os/sim_mujoco/` | MuJoCo の器具ツイン（電動ピペット、遠心機ローター、プレス治具）と参照実験室 |
| `biospatial_os/sim_isaac/` | Isaac Sim バックエンド（世界・カメラ・GL と一致する行列） |
| `biospatial_os/labrules/`, `mfg/`, `labbench/` | ローター釣り合い・ピペット操作・公差・配置の判定ルール |
| `datasets/biospatial-labware/` | 12 種のラボ器具、410 件の器具レコード、4 シーンのパラメトリックなカタログとスキーマ |
| `datasets/p0_capture/` | 合成 RGB-D とマスクのサンプル 24 組 |
| `docs/` | 設計・移植・検証の技術文書とベンチマーク（[docs/README.md](docs/README.md)、[docs/benchmarks/](docs/benchmarks/)） |
| `experiments/` | ベンチと検証スクリプト |
| `tests/` | 200 件超のユニット・統合テスト |

### ROS 2 への移植を前提にしたインターフェース

`biospatial_os/interfaces/` は、将来の ROS 2 ノードと現在の in-process 実装が同じ語彙を使えるように切っています。

- `Frame` は RGB・非線形深度（OpenGL の深度バッファ）・セグメンテーション・カメラ行列をまとめた、カメラドライバと知覚の間の契約です。PyBullet・Isaac Sim・将来の実カメラドライバが同じ構造を返します
- `messages.py` のデータクラスは ROS 2 のカスタムメッセージ（例: `LabwarePose.msg`）に対応する形にしています
- `TFTree.publish / lookup` は `/tf` のブロードキャストと参照に対応し、`perception/pipeline.py` が推定結果を発行、動作計画側がラベルで引きます

トピック配信の Pub/Sub バス、QoS、TF ブリッジ、複数ストリームの時刻同期・収録・再生は `biospatial_os/bus/` と `biospatial_os/streams/` にインプロセス実装があり、テストとベンチで検証しています（[docs/pubsub-bus.md](docs/pubsub-bus.md)、[docs/multi-sensor-sync.md](docs/multi-sensor-sync.md)）。ROS 2 のメッセージ定義・QoS・時刻同期の設計契約は [docs/ros2-interface.md](docs/ros2-interface.md) にまとめており、`rclpy` / DDS の実行ノードは未実装です。

## 研究ノート・ベンチマーク

実装した機能については、設計と計測結果を `docs/` にまとめています。すべてコマンドで再現できます。

| ドキュメント | 内容 | 再現コマンド | 主な結果 |
|---|---|---|---|
| [docs/pubsub-bus.md](docs/pubsub-bus.md) | QoS 付き Pub/Sub バス、TF ブリッジ、収録・再生 | `python experiments/bench_bus.py` | 20,000 件を 2 購読者へ 32 ms で配信（約 124 万配信/秒） |
| [docs/multi-sensor-sync.md](docs/multi-sensor-sync.md) | 非同期ストリームの時刻同期と収録・再生 | `python experiments/bench_stream_sync.py` | 3 × 30 Hz で平均スパン 0.50 ms、出力 579 組、再生一致 |
| [docs/benchmarks/pose-synthetic.md](docs/benchmarks/pose-synthetic.md) | 合成点群での 6DoF 姿勢推定（PCA・高さ補正 PCA・モデル ICP） | `python experiments/bench_pose_synthetic.py` | 遮蔽なしで高さ補正 PCA 1.00、モデル ICP 0.87、Z 補正なし PCA 0.00（Z バイアス 10.7 mm）。遮蔽あり 0.20 / 0.27 |
| [docs/benchmarks/behavior-cloning.md](docs/benchmarks/behavior-cloning.md) | 模倣学習（線形 vs MLP） | `python experiments/bench_behavior_cloning.py` | シード 0 の閉ループ成功率 18.5% → 94.5%、10 シード平均 23.9% → 93.9% |
| [docs/benchmarks/vla-policy.md](docs/benchmarks/vla-policy.md) | VLA（画像＋言語指示→行動）の参照実装とアブレーション | `python experiments/bench_vla.py` | シーン分離・10 シードで未見ペア 99.4%（95% CI 98.7〜99.7%）、注意位置一致 100%、言語なし学習 21.7%、平坦化 MLP 21.0% |
| [docs/ros2-interface.md](docs/ros2-interface.md) | ROS 2 への移植設計（トピック・メッセージ・TF・時刻同期） | — | 設計契約。ROS 2 ランタイムは未実装 |

## テスト

```bash
# PyBullet なし: 236 passed, 12 skipped（PyBullet を使う 7 ファイルは skip）
pytest -q -m "not slow"

# PyBullet あり（requirements-sim.txt を導入した Linux/WSL など）
pytest -q -m "not slow"
pytest -q -m slow tests/test_mobile_manipulation.py
pytest -q tests/test_messages.py tests/test_tf.py tests/test_pose.py tests/test_pointcloud.py tests/test_learning_cycle.py
```

同じコマンドをまとめた `scripts/ci.sh` を用意しています（Python 3.12 の Linux 環境で PyBullet を入れると slow テストまで実行できます）。

```bash
bash scripts/ci.sh
```

## 制限事項

- シミュレーション専用です。実機のロボットアーム・カメラ・USB デバイスのドライバは含みません
- 知覚の入力はシミュレータのインスタンスマスク（`SimMaskDetector`）で、実カメラの検出器は未接続です。姿勢推定は器具の既知寸法と直立の事前分布（`_apply_upright_prior`）を使い、roll/pitch を 0、Z を既知の器具高さに固定しています
- ROS 2 の実行ノード（`rclpy` / DDS）は未実装です。`biospatial_os/bus/` の `reliability` はメタデータのみでロスを模擬せず、QoS 互換性判定もありません。`streams/` の同期器は ROS 2 の最小スパン探索ではなく簡略化した貪欲法です。`spin_once` は登録順で、ラウンドロビンではありません
- シミュレーションの知覚は 1 台のカメラから RGB・深度・マスクを同時に取得する前提です。複数デバイスの同期・収録は `streams/` の合成ストリームで検証しており、実カメラやハードウェアトリガでの検証は未実施です
- `autolab` の機器ドライバはシミュレーション実装のみです
- 公開版の検証表のうち、PyBullet 2,080 エピソード・Isaac Sim 20/20・IIV-Bench の数値は非公開環境の参考値で、公開版だけでは再現できません（生ログ非公開）
- VLA は 16 × 16 の合成卓上画像・4 行動・NumPy の小規模参照実装です。事前学習済み視覚言語モデル、連続 6DoF 行動、実カメラや実機のデモンストレーションデータは含みません。このタスクでは正解は色トークンだけで決まり、動詞・名詞は distractor です
- 模倣学習ベンチの生徒は専門家と同じ完全状態ベクトルを見ます（画像入力・部分観測ではありません）
- `run_iiv_bench.py` は入力データが公開版に無いため実行できません

## ライセンス

PolyForm Noncommercial License 1.0.0 です。研究・学習・大学・公的機関は無償で利用できます。企業の製品・有償サービス・営利目的での利用は別途の商用ライセンスが必要です（[LICENSE](LICENSE)、[COMMERCIAL.md](COMMERCIAL.md)）。
