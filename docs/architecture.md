# アーキテクチャ

## 全体の流れ

1. **指示の解釈（`biospatial_os/protocol/`）**
   自然言語の指示を `TaskGraph` に変換します。`ANTHROPIC_API_KEY` があれば Claude を使い、無ければオフラインのキーワードパーサを使います。どちらの経路でも同じ JSON スキーマで検証し（`schema.py`）、知覚・動作のパラメータを LLM が上書きできないよう、許可したフィールドだけを通します。
2. **知覚（`biospatial_os/perception/`）**
   `Frame`（RGB、非線形の OpenGL 深度バッファ、インスタンス ID のセグメンテーション、view/proj 行列）を受け取り、検出 → 深度補完 → 逆投影による点群化 → 統計的な外れ値除去 → 6DoF 姿勢推定（PCA の粗推定 → point-to-point ICP の微調整）を行います。結果は `LabwarePose`（メートル単位の並進、単位クォータニオン、信頼度）として `TFTree` に発行します。
3. **把持・配置と検証（`biospatial_os/motion/`, `recovery/`）**
   IK とウェイポイントで接近・把持・搬送・配置を行います。把握は「揃ったら拘束」で近似しますが、把持ゲート（XY 30 mm）と持上げ後の再知覚による検証を必ず通します。失敗時は再観測し、走っている平均との融合推定でリトライします。観測のたびにアームをカメラの視界から退避させる look-then-move が前提です（遮られると点群の重心が約 40 mm ずれるため）。
4. **移動（`biospatial_os/nav/`）**
   AABB から作った占有格子をロボット半径で膨張させ、A* と直線ショートカットで経路を計画します。対象のステーションの両端から搭載カメラで探し、ドッキング候補を選び、加速度制限付きの pure pursuit で追従します。スタックしたら地図を引き直して再計画し、床以外との接触は失敗として扱います。
5. **監査（`biospatial_os/compliance/`）**
   プロトコル解釈・姿勢推定・動作・把持の判定を JSON Lines で追記します。各行は前の行の SHA-256 を持ち、`verify()` で削除・改ざん・並べ替えを検出できます（`BIOSPATIAL_AUDIT_KEY` を設定すると HMAC になります）。
6. **継続学習（`biospatial_os/learning/`）**
   監査ログを実行単位に分割し、イベントから失敗タグ（把持失敗、配置不合格、知覚ミスなど）を付けて `EpisodeRecord` に変換します。ドメインプラグイン（ラボ配置・製造挿入）が収集と評価を供給し、`run_cycle()` が「収集 → レジストリ登録 → 学習 → ゲート評価 → 昇格」を回します。未達のモデルはレジストリに `promoted=false` で残します。
   模倣学習の 2 経路はどちらも「専門家（既存の IK と経路計画）が見える答えを、生徒には渡さない」構成です。
   - `wetlab_reach_il.py`: 生徒はカメラ画像・関節角・手先位置・固定の言語指示を見る
   - `wetlab_isaac_il.py`: 生徒は手先位置と 4 種類の課題番号だけを見る。届かない残りは IK が運ぶハイブリッド構成
7. **無人実験（`biospatial_os/autolab/`）**
   プロトコルに容量・時間窓・器具ルールを与え、実行前に模擬機器の複製上で最後まで通すプリフライトを行います。実行中は一時エラーだけを有界回数リトライし、それ以外はチェックポイントを書いて止まります。機器は `Device` のコマンド・状態・エラー契約（`transient` の有無）で抽象化してあり、シミュレーション実装を実ドライバに差し替える構造です。

## トピック通信と複数センサー同期

アプリケーション層は直接呼び出しに加えて、インプロセスの Pub/Sub バス（`biospatial_os/bus/`）とストリーム同期（`biospatial_os/streams/`）で接続できます。どちらも ROS 2 の API と概念に対応させてあり、トランスポートを `rclpy` / DDS に差し替えるときの境界になります。

- `MessageBus` はトピックごとの Publisher / Subscription、連番、整数ナノ秒のタイムスタンプ、`QoSProfile(reliability, durability, history)` を持ちます。`durability` と `history` は配信に反映し、`transient_local` の購読者は後から参加しても保持された直近メッセージを受け取れます。`reliability` はメタデータのみでロスは模擬しません。エグゼキュータは `spin_once` / `spin_until_idle` の単一スレッドで、登録順にコールバックを実行します
- `PosePublisher` は `/perception/labware_poses` に `LabwarePose` を発行し、`TFTreeSubscriber` が `TFTree` を更新します。知覚 → 動作計画の受け渡しをトピック経由にした形です
- `ApproximateTimeSynchronizer` は非同期な複数ストリーム（カメラ・関節状態・IMU など）から、先頭の時刻の広がりが `slop_ns` 以内なら即出力する貪欲法でタプルを出します（ROS 2 の最小スパン探索ではありません）。`LatestCache` は制御ループ向けに、全ストリームが揃って鮮度内の最新スナップショットを返します
- `StreamRecorder` / `BusRecorder` は JSONL に収録し、`replay_recording` で同じタイムスタンプのまま再生できます
- 設計と計測結果は [pubsub-bus.md](pubsub-bus.md)、[multi-sensor-sync.md](multi-sensor-sync.md) にあります

## 模倣学習の参照実装

`biospatial_os/learning/behavior_cloning.py` に、閉じた形のリッジ回帰 `LinearClone` と 2 隠れ層 tanh の `MLPClone`（NumPy、Adam、L2、パラメータの JSON 保存）があります。`experiments/bench_behavior_cloning.py` は 2 リンクアームの到達タスクで専門家のデモンストレーションを集め、1 ステップの行動誤差と閉ループ成功率を比較します（結果は [benchmarks/behavior-cloning.md](benchmarks/behavior-cloning.md)）。

## VLA（Vision-Language-Action）の参照実装

`biospatial_os/learning/vla.py` は、16 × 16 の卓上 RGB 画像・3 トークンの言語指示（動詞・色・名詞）・手先位置から 4 方向の行動を選ぶ `VLAPolicy` を実装しています。このタスクでは正解のターゲットは色トークンだけで決まり、動詞・名詞は distractor です。パッチ視覚エンコーダ（平均 RGB パッチ → 共有 MLP）、言語エンコーダ、言語クエリとパッチ特徴の内積による注意、注意重みでパッチ中心座標を加重平均したターゲット位置推定、行動ヘッドで構成します。逆伝播は NumPy で手書きし、テストで数値勾配と照合しています。`experiments/bench_vla.py` は 6 組の（動詞, 色）ペアの専門家デモで学習し、シーンを学習と分離した評価で、残り 3 組の未見ペア・反事実の色差し替え・動詞・名詞の差し替え・言語なし学習・言語除去（OOD）・空白画像（OOD）・ランダム行動・平坦化 MLP ベースラインを比較します（結果は [benchmarks/vla-policy.md](benchmarks/vla-policy.md)）。

## バックエンドの差し替え

シミュレータ固有の型が知覚や計画へ漏れないよう、契約を `interfaces/` と小さなプロトコルに寄せています。

| 契約 | 定義 | PyBullet | Isaac Sim | MuJoCo | 実機（未実装） |
|---|---|---|---|---|---|
| RGB-D キャプチャ | `interfaces/frame.py` の `Frame` | `sim/cameras.py` | `sim_isaac/cameras.py` | 対象外 | カメラドライバ |
| 世界と器具 | `World` の属性（bodies, specs, arm_joints など） | `sim/world.py` | `sim_isaac/world.py` | `sim_mujoco/` | ロボットドライバ |
| 動作 | `motion` の移動・把持・配置関数 | `motion/planner.py` | `motion/isaac_planner.py` | `sim_mujoco/lab_arm.py` | MoveIt 2 など |
| 姿勢の出力先 | `TFTree.publish / lookup` | 共通 | 共通 | 共通 | `/tf` |

知覚のテストは `Frame` と点群だけを入力にするので、シミュレータ無しで CPU 上で実行できます。

## ラボ器具カタログ

`datasets/biospatial-labware/` に、SBS/SLAS の寸法から作ったパラメトリックな器具メッシュ、器具レコード、シーン、JSON Schema、生成・検証スクリプトがあります。`manifest.json` は件数と ID の一覧を持ち、`biospatial_os/labware_dataset/` のローダから `LabwareSpec` に変換してシミュレーションに渡します。

```bash
python datasets/biospatial-labware/scripts/validate_catalog.py
```

`build_catalog.py` は初期カタログを生成するスクリプトで、実行すると現在コミットされているキュレーション済みカタログを上書きします（再生成結果が現在のカタログと一致する保証はありません）。通常の検証では `validate_catalog.py` だけを実行してください。

## テストの方針

- 知覚・姿勢推定・点群・メッセージ・プロトコル・学習・監査は NumPy だけで動くテストで検証します
- PyBullet を使う統合テストは、物理で壁に阻まれること、把持・配置の成否を ground truth ではなく観測から判定することを確認します
- ベンチは実行前に合格ラインの数値を決め、結果と一緒に記録します。通らなかったものは原因を `findings.md` に残します
