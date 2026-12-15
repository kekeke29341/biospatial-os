# インプロセス Pub/Sub バス

`biospatial_os/bus/` は、知覚ノード・TF 購読者・動作計画・監査ログの間をトピックでつなぐ、依存ゼロの Publisher/Subscriber 実装です。将来 `rclpy` / DDS に置き換えるときアプリ側のコードを変えなくて済むよう、ROS 2 の QoS のうちパイプラインが使う範囲を再現しています。

## 設計

| 要素 | 内容 |
|---|---|
| `MessageBus` | トピックごとの購読者・発行者の管理、連番 `sequence` の付与、明示的なエグゼキュータ（`spin_once` / `spin_until_idle`） |
| `Publisher.publish(payload, stamp_ns=...)` | `Envelope(topic, payload, stamp_ns, sequence, publisher_id)` を購読者へ配る。時刻未指定ならバスクロック |
| `QoSProfile(reliability, durability, history)` | `reliable` / `best_effort`、`volatile` / `transient_local`、保持数 `history` |
| `Subscription` | 有界キュー（溢れたら最古を捨てて `dropped` に計上）。コールバック実行または `take()` で取り出し |
| `PosePublisher` / `TFTreeSubscriber` | `LabwarePose` を `/perception/labware_poses` に流し、購読側が `TFTree` を更新するブリッジ |
| `BusRecorder` / `read_recording` / `replay_recording` | JSONL への記録と再生 |

`transient_local` の Publisher は直近 `history` 件を保持し、後から購読を開始した `transient_local` の Subscriber にその範囲でリプレイします。`volatile` の Subscriber には過去のメッセージを配りません。

## 使い方

```python
from biospatial_os.bus import MessageBus, PosePublisher, QoSProfile, TFTreeSubscriber

bus = MessageBus()
perception = PosePublisher(bus, publisher_id="spatial_perception_node")  # transient_local, history=10
tf_listener = TFTreeSubscriber(bus)                                      # volatile でも可

perception.publish_pose(pose, stamp_ns=123_000_000)
bus.spin_until_idle()          # 登録順にコールバックを実行
print(tf_listener.tf.lookup(pose.label))
```

好きなトピックを購読する例:

```python
seen = []
bus.subscribe("/perception/labware_poses", lambda env: seen.append(env.payload),
              qos=QoSProfile(reliability="reliable", history=100))
```

コールバックの中で新しいメッセージを発行しても、`spin_until_idle()` が後続のスピンで処理します。プル型で読みたい場合はコールバックを渡さずに `sub.take()` を使います。

## ROS 2 との対応

| この実装 | ROS 2 (`rclpy`) |
|---|---|
| `bus.create_publisher(topic, qos=QoSProfile(...))` | `node.create_publisher(MsgType, topic, qos_profile)` |
| `bus.subscribe(topic, callback, qos=...)` | `node.create_subscription(MsgType, topic, callback, qos_profile)` |
| `best_effort` / `reliable` | `QoSReliabilityPolicy.BEST_EFFORT` / `RELIABLE` |
| `transient_local` + `history` | `QoSDurabilityPolicy.TRANSIENT_LOCAL` + `QoSHistoryPolicy.KEEP_LAST(depth)` |
| `spin_once()` / `spin_until_idle()` | `rclpy.spin_once(node)` / マルチスレッドエグゼキュータ |
| `PosePublisher` / `TFTreeSubscriber` | カスタムメッセージ `LabwarePose` の発行と `tf2_ros.TransformBroadcaster` / `Buffer` |
| `BusRecorder` | `rosbag2` の record |

メッセージ型とトピック名の対応は [ros2-interface.md](ros2-interface.md) にまとめています。

## 検証結果

`python experiments/bench_bus.py` の実行結果です（Python 3.12、1 プロセス、`LabwarePose` 20,000 件を 2 購読者へ配信、5,000 件を JSONL に収録・再生。数値は環境依存）。

| 項目 | 結果 |
|---|---:|
| 配信（20,000 件 × 2 購読者） | 合計 32.2 ms（publish 20.0 ms + spin 10.6 ms） |
| スループット | 約 124 万メッセージ配信/秒、1 配信あたり約 0.8 µs |
| JSONL 収録（5,000 件） | 34.9 ms、1,451 KB |
| JSONL 再生（5,000 件） | 27.1 ms、全件が購読者に到達 |

## 制限事項

- 1 プロセス内のみで、DDS のディスカバリ・ネットワーク転送・シリアライズは再現しません
- `history` を超えると最古のメッセージを捨てます（`reliable` でのブロッキングや再送は未実装）
- トピック名は完全一致のみで、ワイルドカードやリマップはありません
- エグゼキュータは単一スレッドで、コールバックは `spin_once` 内で同期実行されます
