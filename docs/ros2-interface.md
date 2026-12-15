# ROS 2 interface design contract

> **Status: design contract for a ROS 2 port; `rclpy` / DDS nodes are not implemented.** このリポジトリは in-process の Python 実装で動いています。トピック配信の相当物は `biospatial_os/bus/`（MessageBus、`PosePublisher`、`TFTreeSubscriber`。`durability` と `history` を実装し、`reliability` はメタデータのみ）、時刻同期の相当物は `biospatial_os/streams/`（簡略化した貪欲法の `ApproximateTimeSynchronizer`、`LatestCache`）に **in-process 実装とテスト** があり、ここではそれを ROS 2 のトピック・メッセージ・TF・時刻同期へどう移すかを書いています。ROS 2 ランタイムそのものは未実装です。

## 1. 現在の契約と ROS 2 の対応

| 現在のコード | 役割 | ROS 2 での対応 |
|---|---|---|
| `interfaces/frame.py` の `Frame` | カメラと知覚の間の RGB-D キャプチャ契約 | `sensor_msgs/msg/Image`（rgb8, 32FC1 depth）、`sensor_msgs/msg/CameraInfo`、カスタム `SegmentationMask` |
| `interfaces/messages.py` の `LabwarePose` | 6DoF 姿勢＋信頼度 | `biospatial_interfaces/msg/LabwarePose`（`std_msgs/Header` 追加） |
| `interfaces/messages.py` の `DetectedObject` | 2D 検出ラベルとインスタンスマスク | `biospatial_interfaces/msg/DetectedObject`（`Header` と `sensor_msgs/Image` マスク） |
| `interfaces/messages.py` の `TaskGraph` / `TaskStep` / `MotionPrimitive` | 検証済みタスクグラフ | `biospatial_interfaces/msg/TaskGraph`、`/orchestrator/task_graph` |
| `interfaces/tf_frames.py` の `TFTree.publish / lookup` | ラベル付き姿勢のフレームストア | `tf2_ros::TransformBroadcaster` と `Buffer.lookup_transform` |
| `bus/` の `MessageBus` と `PosePublisher` / `TFTreeSubscriber`（in-process 実装済み） | トピック配信、QoS、TF 更新 | `rclpy` の Publisher / Subscription、`tf2_ros` |
| `streams/` の `ApproximateTimeSynchronizer` / `LatestCache`（in-process 実装済み） | 複数ストリームの時刻同期と最新スナップショット | `message_filters` の ApproximateTime / Cache |
| `compliance/audit.py` の `AuditLog` | ハッシュチェーン監査ログ | `/audit/events`（`biospatial_interfaces/msg/AuditEvent`）を受ける監査ノード |

`Frame` には現在タイムスタンプと `frame_id` がありません。ROS 2 移植時は `builtin_interfaces/Time stamp` と `string frame_id` を追加し、ドライバで取得時刻を付ける前提です。

## 2. ノード構成（案）

```text
┌──────────────────┐   /camera/color/image_raw      ┌─────────────────┐
│ rgbd_camera_node │   /camera/depth/image_rect     │ perception_node │
│ (driver / sim)   │──▶/camera/color/camera_info ───▶│ detect → depth  │
└──────────────────┘   /camera/segmentation        │ → cloud → 6DoF  │
                                                     └───────┬─────────┘
                                                             │ /perception/labware_poses
                                                             │ /tf, /tf_static
┌──────────────────┐   /orchestrator/task_graph     ┌────────▼─────────┐
│ protocol_node    │──▶ (Action: ExecuteStep) ─────▶│ orchestrator /   │
│ (Claude / offline)│                               │ recovery_node    │
└──────────────────┘                               └───┬──────┬───────┘
                                                       │      │
                                     ┌─────────────────▼┐  ┌──▼─────────────┐
                                     │ motion_node      │  │ nav_node       │
                                     │ (MoveIt 2 等)    │  │ (Nav2 等)      │
                                     └─────────────────┘  └────────────────┘
                                                     │
                                              ┌──────▼──────────┐
                                              │ audit_node      │
                                              └─────────────────┘
```

- 知覚のコア（検出インターフェース、深度補完、点群、ICP）は ROS 2 に依存させず、アダプタノードだけが `rclpy` を触る
- `motion_node` と `nav_node` は差し替え可能なアクションサーバとして定義し、PyBullet / Isaac Sim のバックエンドはテスト用の同じアクションを提供する
- `orchestrator` は従来どおり「検証 → リトライ」の契約を持ち、ROS 2 側ではアクションの結果とフィードバックに写す

## 3. トピック・QoS（案）

| トピック / アクション | 型 | QoS / 方針 |
|---|---|---|
| `/camera/color/image_raw` | `sensor_msgs/msg/Image` | Sensor Data QoS（Best Effort, Volatile, Keep Last 1）、`frame_id=camera_color_optical_frame` |
| `/camera/depth/image_rect` | `sensor_msgs/msg/Image`（32FC1、メートル） | 同上。`Frame.depth` は正規化深度なので、ドライバ側で linear depth に変換するか、DepthImage 契約を明示する |
| `/camera/color/camera_info` | `sensor_msgs/msg/CameraInfo` | 同上。`K` は `projection` の `proj_matrix` と整合させる |
| `/camera/segmentation` | `biospatial_interfaces/msg/SegmentationMask` | 同上（シミュレーション用。実機ではインスタンスセグメンテーションノードの出力） |
| `/perception/labware_poses` | `biospatial_interfaces/msg/LabwarePose` | Reliable, Keep Last 10。`header.stamp` はキャプチャ時刻、`frame_id=world` |
| `/tf`, `/tf_static` | `tf2_msgs/msg/TFMessage` | 標準の tf2 QoS。`world → labware/<label>` とカメラの外部パラメータ |
| `/orchestrator/task_graph` | `biospatial_interfaces/msg/TaskGraph` | Reliable, transient_local で購読者へ最新を配る |
| `execute_step`（Action） | カスタム `ExecuteStep.action` | フィードバックに現在のステップと検証結果、リザルトに成否と監査 ID |
| `/audit/events` | `biospatial_interfaces/msg/AuditEvent` | Reliable, Keep Last 1000。監査ノードが JSONL に永続化 |

### メッセージ定義の例

```text
# biospatial_interfaces/msg/LabwarePose.msg
std_msgs/Header header
string label
string key                 # カタログ上の器具 ID（任意）
geometry_msgs/Pose pose    # translation [m] + 単位クォータニオン
float32 confidence
```

```text
# biospatial_interfaces/msg/SegmentationMask.msg
std_msgs/Header header
uint32 height
uint32 width
uint32[] instance_ids     # ピクセル値に含まれるインスタンス ID
uint8[] mask              # 幅 × 高さ、32 bit ID をバイト列で保持（または Image 型に分離）
```

## 4. 複数センサーの時刻同期

シミュレーションでは 1 台のカメラから RGB・深度・マスクを同時に取得しています。異なるストリーム（カメラ・関節状態・IMU など）をソフトウェアで時刻合わせする `ApproximateTimeSynchronizer` と `LatestCache` は `biospatial_os/streams/` にインプロセス実装があり、JSONL の収録・再生も含めてテストしています（[multi-sensor-sync.md](multi-sensor-sync.md)）。実カメラやハードウェアトリガでの検証は未実施です。ROS 2 に移植するときは次の方針を取ります。

1. **取得時刻のスタンプ**をドライバ層で付ける（カメラのハードウェアタイムスタンプがあればそれを優先し、無ければ受信時刻）
2. RGB・深度・マスクは同一カメラの原子スナップとして 1 つのドライバノードから同じ `stamp` で発行する
3. 異なるセンサー（例: 複数カメラ、IMU、ロボットの関節状態）を組み合わせる場合は `message_filters::sync_policies::ApproximateTime` を使い、スロップを明示する。ハードウェアトリガが使えるならそちらを優先する
4. 知覚は「キャプチャ時刻の `stamp` で TF を引く」を守る。最新の TF を引くと、移動中のアームの姿勢と画像の時刻がずれる
5. シミュレーションでは `/clock` を配信し、`use_sim_time=true` で再現性を揃える
6. 時刻同期のテストは rosbag2 の再生と `launch_testing` で行い、対応するフレームの `stamp` 差が許容スロップに収まることを確認する

## 5. 移植の順序（案）

1. `biospatial_interfaces` パッケージにメッセージを定義し、現在のデータクラスとの相互変換テストを書く
2. `Frame` を ROS 2 の `Image` / `CameraInfo` アダプタで生成し、既存の知覚パイプラインをそのまま通す
3. `perception_node` と `tf2_ros` ブロードキャスタを作り、`TFTree` を置き換える
4. `execute_step` アクションで既存の `RecoveryAgent` と動作計画をラップする
5. 最後にシミュレーションのクロックと rosbag 再生で同期のテストを追加する

各段階で、ROS 2 に依存しないコアのテスト（`tests/test_pose.py`、`tests/test_pointcloud.py`、`tests/test_messages.py`、`tests/test_tf.py` など）がそのまま回帰テストとして使えます。
