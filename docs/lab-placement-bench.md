# Lab Placement Bench v0 (F0.1 / L1 / I4 / I7)

2026-11-10 / 実機アーム不要。仕様は実行前にこの文書で凍結。

## 0. 一文

散乱したラボウェアを定位置スロットへ片づける。成功は「正しい巣に入ったか」
(姿勢段階)と「遠心が回るか」(器具段階)の二段で採点する。

## 1. シーン

| 要素 | 定義 |
|---|---|
| 可動物 | `well_plate`, `tube_rack`, および遠心向けプレート 2–4 枚 |
| ホームスロット | plate nest A / rack nest B / centrifuge nest(`HOME_SLOTS`) |
| 初期分布 | ベンチ上の一様乱数 XY(シード再現可) |
| 設置残差 | σ = 9 mm 等方ガウス(実測スタック中央値帯) |
| 手順上限 | 20 ステップ(置き直し reseat も消費) |

## 2. エージェント

| 名前 | 挙動 |
|---|---|
| `nearest` | 幾何的に近い巣へ投下。遠心は `generic_nearest`(質量無視・拒否なし) |
| `lab_policy` | 地図通りの巣 + `mass_balanced_refuse` + reseat×3 |

## 3. 成功定義

| 段階 | 条件 |
|---|---|
| 完遂(L1) | 全物が意図ホームへ、巣は半径 15 mm、遠心は姿勢許容 25 mm、≤20 step |
| 器具(I7) | perched 無しかつ `Δm_eq ≤ 30 g` |
| 規則違反(I4) | 着座済みの完遂エピソードのうち `balance_ok=false` の率 |

拒否(`bucket=-1`)はステップ成功扱い(次バッチへ見送る)。空ロータは器具 OK。

## 4. ゲート(実行前宣言)

| ID | ゲート |
|---|---|
| L1.ON | lab_policy 完遂率 ≥ 0.90 (n≥100) |
| L1.OFF | lab_policy − nearest の完遂差 ≥ 0.15 |
| I4 | lab_policy の balance violation(着座済み) < 0.05 |
| I7 | lab_policy − nearest の instrument_ok 差 ≥ 0.15 |

## 5. 実行

```bash
python experiments/run_lab_placement_bench.py --n 100
```

実装: `biospatial_os/labbench/placement.py`。
