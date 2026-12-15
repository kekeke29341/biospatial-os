# 複数センサーの時刻同期と収録

`biospatial_os/streams/` は、カメラ・IMU・関節状態のように周期も到着遅延も異なるストリームを、共通のタイムスタンプでまとめるためのモジュールです。ROS 2 に依存せず、NumPy と標準ライブラリだけで動きます。

## 構成

| クラス / 関数 | 役割 |
|---|---|
| `SensorSample(stream, stamp_ns, data, sequence)` | 1 デバイスの 1 サンプル。時刻は整数ナノ秒（単調クロックまたはシミュレーション時刻） |
| `ApproximateTimeSynchronizer(streams, queue_size, slop_ns, out_of_order_window_ns)` | N ストリームから、時刻の広がりが `slop_ns` 以内のタプルを出力 |
| `LatestCache(streams, max_age_ns)` | 制御ループ向け。全ストリームが揃い、かつ `max_age_ns` 以内の最新スナップショットだけを返す |
| `StreamRecorder` / `read_recording` / `replay_recording` | JSON Lines への収録と再生。NumPy 配列や dataclass も保存可能 |
| `SyncStats` | 出力数、非同期で捨てた数、遅着で捨てた数、溢れ、平均・最大スパン |

## 同期アルゴリズム

`ApproximateTimeSynchronizer.push(sample)` はサンプルを追加し、次の貪欲なヘッドスキャンを繰り返します。

1. 全ストリームのキューに要素があるあいだ、
2. 各キューの先頭の `stamp_ns` の最大値と最小値の差（スパン）を計算し、
3. `スパン <= slop_ns` なら全先頭を 1 タプルとして出力、
4. そうでなければ最小時刻のストリーム（遅れている側）の先頭を捨てて `dropped_unsync` に数え、2 に戻る。

到着順が入れ替わったサンプルは、`out_of_order_window_ns` の範囲内なら時刻順の位置に挿入し、それを超える遅着は `dropped_late` として捨てます。キューが `queue_size` を超えたら最も古いものを捨てます（`dropped_overflow`）。

これは `message_filters.ApproximateTimeSynchronizer` の考え方を簡略化した**貪欲法**の参照実装です。ROS 2 の実装はスパンが最小になる組み合わせを探索しますが、この実装は先頭のスパンがスロップ内なら即座に出力します（例: a@0 と b@4ms が揃うと、より近い将来の組み合わせを待たずに出す）。同じ結果になることは保証しません。定周期・有界ジッタの合成データで決定的に検証しています。

## 使い方

```python
from biospatial_os.streams import ApproximateTimeSynchronizer, SensorSample

sync = ApproximateTimeSynchronizer(
    ["camera", "joint_state", "imu"],
    queue_size=10,
    slop_ns=5_000_000,              # 5 ms
    out_of_order_window_ns=20_000_000,
)
for sample in arrivals:             # 到着順
    for camera, joints, imu in sync.push(sample):
        run_control_step(camera, joints, imu)
print(sync.stats.summary())
```

制御ループで「最新の完全なスナップショット」だけ欲しいときは `LatestCache` を使います。

```python
from biospatial_os.streams import LatestCache

cache = LatestCache(["camera", "joint_state", "imu"], max_age_ns=60_000_000)
cache.update(sample)
snapshot = cache.snapshot(now_ns)   # 揃っているか古すぎれば None
```

収録と再生:

```python
from biospatial_os.streams import StreamRecorder, read_recording, replay_recording

with StreamRecorder("output/session.jsonl") as recorder:
    for sample in arrivals:
        recorder.record(sample)

sync2 = ApproximateTimeSynchronizer(["camera", "imu"], slop_ns=5_000_000)
emitted = replay_recording("output/session.jsonl", sync2)   # 元と同じタプル列
```

## 検証結果

`python experiments/bench_stream_sync.py --json docs/benchmarks/stream-sync.json` の実行結果です（20 秒、ドロップ 1%、到着スパイク 0.3%、ガウスジッタ付きの合成データ。ウォームアップなしの単発計測で、数値は実行環境に依存します。生データは `docs/benchmarks/stream-sync.json`）。

| 条件 | 入力サンプル | 出力タプル | 非同期で破棄 | 遅着破棄 | 平均スパン | スループット | `LatestCache` 完全率 (50 Hz, 60 ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 3 × 30 Hz（カメラ・関節・力覚） | 1,782 | 579 | 41 | 4 | 0.50 ms | 約 87 万サンプル/秒 | 0.974 |
| 30 / 100 / 200 Hz（カメラ・関節・IMU） | 6,535 | 581 | 4,737 | 2 | 3.13 ms | 約 63 万サンプル/秒 | 0.932 |

- 出力タプル数は最も遅いストリームのレート（20 秒 × 30 Hz ≈ 600、ドロップ分を除く）で頭打ちになります。速いストリームの余ったサンプルは非同期として捨てられます。高レートの IMU を窓ごとに集約したい場合は、同期の前段でダウンサンプルするか、`LatestCache` を使って制御周期に合わせて読む設計が適しています。
- 収録した JSONL を再読み込みして新しい同期器に流すと、出力タプル数・平均スパンとも一致します（`deterministic_replay: true`、207 KB / 761 KB）。
- 1,782 サンプルの収録は 5.4 ms、再生は 19.8 ms でした（実測値は環境依存）。

## ROS 2 との対応

| この実装 | ROS 2 |
|---|---|
| `SensorSample.stream` | トピック名 |
| `SensorSample.stamp_ns` | `std_msgs/Header.stamp` |
| `ApproximateTimeSynchronizer` | `message_filters.ApproximateTimeSynchronizer`（Subscriber のキューと slop を設定） |
| `LatestCache` | `message_filters::Cache` または各トピックの `transient_local` + `take()` |
| `StreamRecorder` / `replay_recording` | `rosbag2` の record / play |

実機ではハードウェアトリガや PTP で取得時刻を揃えられるならそちらを優先し、ソフトウェア同期はその補助に使います。

## 制限事項

- スレッドや複数プロセスは扱わず、1 プロセス内で到着順に `push` する前提です
- タイムスタンプは整数ナノ秒で、クロックのドリフト補正やオフセット推定は含みません
- `LatestCache` はストリームごとに最新 1 サンプルだけを保持します
- 高レートのストリームを間引く機能はありません（上記のとおり前段でレートを合わせる想定）
- `stamp_ns` は整数（Python の int と NumPy の整数型）を受け付けますが、float は受け付けません。`SyncStats.spans_ns` は出力数に比例して増え続けるため、長時間運用ではメモリに注意が必要です
