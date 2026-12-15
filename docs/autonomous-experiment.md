# 無人実験レイヤ (`biospatial_os/autolab/`)

2026-11-17。シミュレーションのみ。実機は動かさない。

`motion/` はプレートを1枚運び、`labrules/` は器具1台を裁定する。人がいない部屋で実験を1本通すには、その上に載る層が要る。このページは、何が欠けていたか、何を入れたか、何がまだ無いかを書く。

## 欠けていたものと、入れたもの

| # | 無人実験に要るもの | 以前の状態 | 入れたもの | 落ちることの確認 |
|---|---|---|---|---|
| 1 | 実験全体の記述 | タスクグラフは pick / place / navigate のみ。`params` は拒否 | `protocol.py`: transfer, mix, centrifuge, incubate, thermocycle, read, wait。容量、設定値、時間、依存、時間窓。未知のキーや範囲外は拒否 | 不正プロトコル 18 種が `ProtocolError` |
| 2 | 動かす前の検証 | 無し。途中で試薬やチップが尽きるまで分からない | `runner.preflight()`: スケジュール、チップ数、状態のコピー上での全手順ドライラン。通らないと `run()` は始まらない | 試薬不足、チップ不足、溢れ、不均衡、過回転、器具なし、温度範囲外、チップ使い回し汚染 |
| 3 | 資材とサンプルの台帳 | チップ4本の在庫、ウェル状態は手順ごとに作り捨て | `state.py`: プレートの所在、ウェルの容量と組成、系譜、チップ残数、チップと一緒に捨てた液量。JSON に直列化 | 収支が 0.01 µL 以内で合う。インキュベータ内のプレートへの分注は拒否 |
| 4 | 器具の指令面 | 物理ツイン（回るか、座るか）はあるが、指令・状態・インターロックが無い | `devices.py`: 分注機、搬送、遠心機、インキュベータ、サーマルサイクラー、プレートリーダー。扉インターロック、設定値の拒否、一過性か否かで分けたエラー、故障注入 | 運転中の扉開、扉開での開始、扉閉での搬入が拒否 |
| 5 | 時間と資源の調停 | 無し | `schedule.py`: 腕1本、器具、プレートの占有。インキュベーション中に別プレートを分注。取り出し遅れ (`max_overrun_s`) と開始遅れ (`max_delay_s`) を計画時に拒否 | 過インキュベーションになる計画、時間窓を外す計画が拒否 |
| 6 | 失敗時の振る舞い | 把持と設置のリトライのみ。中断したら最初から | `runner.py`: 一過性エラーは上限つきリトライ。それ以外はチップを捨てて一時停止し、人を呼ぶ。操作ごとにチェックポイント。再開時、液が動いた可能性のある操作は `redo` / `skip` を人が決める | リトライ枯渇で停止、クラッシュ後の無断再開は拒否、別プロトコルや切り詰めた監査ログでは再開不可、器具は二重に始動しない |
| 7 | 結果の判定 | 無し | `qc.py`: ブランク上限、反復 CV、単調性、希釈倍率、Z′。`accept` / `repeat` / `escalate` | 誤った `skip`、ブランク異常が `repeat`。時間窓の逸脱と再開が `escalate` |
| 8 | 証跡 | ハッシュチェーン監査ログ（既存） | 全操作、リトライ、逸脱、停止、再開を同じログに記録。チェックポイントがチェーン先頭を保持し、再開時に照合 | 改ざんと切り詰めを再開時に検知 |

## 動かす

```bash
pytest tests/test_autolab.py -q

python -m biospatial_os.app.run_experiment experiments/protocols/dye_serial_dilution.json \
    --cell experiments/protocols/cell_sim.json --dry-run

# 搬送を3回失敗させる → 一時停止 (exit 3) → 再開
python -m biospatial_os.app.run_experiment experiments/protocols/dye_serial_dilution.json \
    --cell experiments/protocols/cell_sim.json \
    --audit run.jsonl --checkpoint run.ckpt.json --inject transport=3
python -m biospatial_os.app.run_experiment experiments/protocols/dye_serial_dilution.json \
    --audit run.jsonl --checkpoint run.ckpt.json --resume
```

終了コード: 0 完了かつ accept、2 プリフライトで拒否、3 一時停止、4 完了したが repeat / escalate、1 入力不正。

故障注入キー: `tip_attach`, `transport`, `centrifuge.start`, `incubator.start`, `thermocycler.start`, `reader.start`, `reader.read`, `crash_after_aspirate`。

## 設計上の決めごと

- **プリフライトは実行器そのもの。** 別のチェッカーを書かず、状態のコピーと故障なしのシミュレーション器具で同じ `_execute()` を回す。検証と実行でモデルがずれない。
- **一過性エラーの契約。** `DeviceError(transient=True)` は「器具は何も変えていない」を意味する。それ以外は自動リトライしない。
- **チップの清浄性はウェル単位。** 空のウェルへ非接触で吐出したチップは元の液へ戻れる（1本で分配）。液に触れたチップが別のウェルへ行けば `labrules.pipette` が汚染として拒否する。
- **中断は逸脱として残る。** 再開した実行は QC が通っても `accept` にならず `escalate` になる。

## まだ無いもの

シミュレーションで閉じられないか、今回は入れていないもの。

| 項目 | 状態 |
|---|---|
| 実機ドライバ | `Sim*` クラスと同じメソッド名で差し替える前提。実装は無い |
| 搬送と既存スタックの接続 | `SimTransport.move` は所在を書き換えるだけ。`motion.Orchestrator` の把持・設置・検証には繋いでいない。既存デモは遠心機へ置くところまでで、取り出しは未実装 |
| 分注と MuJoCo セルの接続 | `SimLiquidHandler` は `labrules.pipette` の解析モデル。`PipetteArmStation` の IK とチップ圧入は通していない |
| 実知覚、SBS 対応グリッパ | 実機導入に向けた残課題（非公開ロードマップ）のまま |
| 自然言語 → 実験プロトコル | JSON を直接書く。LLM パーサは `protocol/` のモーション用のみ |
| シール、蓋、蒸発、デッドボリューム、液面検知 | モデルに無い |
| 多チャンネルピペット、1000 µL 超の分割分注 | 無い。範囲外の容量は拒否 |
| 停止中の経過時間 | 再開時の時計はチェックポイントの時刻から。実時計を渡せば測れる |
| クラッシュ時の操作内状態 | チェックポイントは操作の前後。操作の途中で動いた液量は記録されない（だから人が決める） |
| 最適スケジューリング | 直列の貪欲法。決定的だが最短ではない |
| 次の実験の設計 | `accept` / `repeat` / `escalate` を返すところまで |
| 非常停止、人の立ち入り、バイオセーフティ | 実験層には無い（歩行者回避は `nav/` にある） |
