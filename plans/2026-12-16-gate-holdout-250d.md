# Phase 1 KPI ゲートのホールドアウトを約250営業日へ延長する（walk-forward ホールドアウト）

作成日: 2026-12-16 JST
状態: **保留**（2026-12-16 判断。`specification_document/06_issues_and_backlog.md` の決定記録を参照）。Step 0 は実施済み（結果は末尾）。Step 1 以降は、ゲートをプール単位の判定へ作り直すときに一緒に再設計する

## 目的

Phase 1 KPI ゲートの判定標本を、直近約60営業日から約250営業日へ増やす。

本物の優位性がある銘柄は「偶然ではない」と統計的に示せるようにする。逆に、短い期間のまぐれで
合格する銘柄は今より確実に落とす。ゲートの合格基準そのもの（平均日次純リターン、Sharpe、
最大DD、ブートストラップ下限 > 0）はゆるめない。

## 背景（2026-12-16 時点の観測）

- 2026-12-12 の保存モデル `per-ticker-v1-20261212T211218-d059d30e7579-f0ffb1b6` は 50/50 銘柄が
  `kpi_failed`。2026-12-08 以降、実行可能シグナルは 0 件（`signals.gate_passed` も全件 false）。
  モデルの生判断（`raw_action`）は毎日 MILD_BUY を 8〜9 件出しているが、すべて HOLD へ縮退している。
- holdout（60行、2026-09-04〜2026-12-04）での内訳（50銘柄中）:

  | 条件 | 満たす銘柄数 |
  | --- | --- |
  | holdout 平均日次純リターン > 0 | 20 |
  | ≥ `min_avg_daily_net_return`（0.01%） | 14 |
  | Sharpe ≥ 0.2 | 18 |
  | ブートストラップ片側90%下限 > 0 | 1 |
  | `independent_signal_cohorts` ≥ 5 | 13（37銘柄が5未満） |

  holdout 平均日次純リターンの中央値は 0.0。最上位の 6857.JP でも holdout の round trip は4回、
  independent cohort は10件にとどまる。
- 2026-11-15 の決定記録（`06_issues_and_backlog.md`）で、holdout 約60日・独立 cohort 約12件では
  偶然の合格が起きる（6098.JP がゲート合格のまま実運用 IC −0.35 で BUY を続けた）ことを確認済み。
  そのときに「holdout の延長（約250日）は学習コストと分割の再設計が要るため別途」とした。
  本計画はその「別途」にあたる。

### なぜ `TRADER_BT_VAL_SIZE=250` に変えるだけではだめか

現行の `src/model.py::train_horizon_models` は「holdout を採点したブースターをそのまま保存して
日次推論に使う」構造になっている（`gate_evidence.split.holdout_model_is_persisted_final = True`。
`model_store` はこれを構造フィールドとして検証し、不一致なら fail-closed にする）。

- 配備モデルの学習プールは `holdout_start - purge_gap` で終わる。holdout を250行にすると、
  **日次推論に使うモデルが約1年前までのデータでしか学習していない**状態になる。
- tuning 行数は `val_size * (n_folds - 1)` で決まる。`val_size=250` にすると、tuning は500行、
  必要行数は約1,300行になり、`validation_years=4`（約980行）を超える。
  引き換えに学習期間が大きく削られるか、`insufficient_rows_for_external_oos` で全銘柄が落ちる。

holdout を延ばすには、分割の設計そのものを変える必要がある。

## 方針

### 採用: walk-forward ホールドアウト（「レシピ」を採点し、配備モデルは最新データで学習し直す）

holdout 約250行を K 個のブロック（既定 K=4、各約62行）に分ける。各ブロックは、その時点で使えた
データだけで作ったモデルと閾値で採点する。

```
|-- train pool --|p|-- tuning(120) --|e|-- B1 --|-- B2 --|-- B3 --|-- B4 --|
                                     ^ M1 はここまでで学習（purge 済み）
                                              ^ M2 はここまでで学習 ...
```

- **M_k（k=1..K）**: ブロック B_k の開始から `purge_gap` を引いた位置までを学習プールとし、
  既存の `train_with_purged_internal_validation`（プール内部で早期停止）を使って学習する。
  B_k を予測させるだけで、学習には一切使わない。
- **M_0**: 初期 tuning 窓の OOS スコアを作るモデル（現行の tuning model と同じ役割）。
- **閾値・較正（ブロックごと）**: B_k の閾値は「B_k の開始から H 行（embargo）前で終わる、
  直近の OOS 予測窓（既定 120 行）」だけで選ぶ。この窓は M_0..M_{k-1} の予測を連結したもの。
  現行の `_split_oos_for_thresholding` の「tuning と holdout が行も実行窓も共有しない」性質は、
  ブロック単位でそのまま保つ。
- **ゲート指標**: B_1..B_K の、ブロックごとの閾値で模擬売買した結果を連結して約250日の holdout 系列を作る。
  既存の `_compute_metrics` / `attach_holdout_significance`（circular moving-block bootstrap、
  `bootstrap_block_days`）/ `_evaluate_gate_rules` を、その系列にそのまま適用する。
- **配備モデル M_final**: 最新のラベル付き行まで（`n - purge_gap`）を学習プールにして作る。
  配備用の閾値は最後の tuning 窓（B_K 末尾の 120 行の OOS 予測）で選ぶ。
  **ゲートが採点するのは「M_final そのもの」ではなく「M_final を作ったのと同じ学習・閾値選択の
  レシピ」になる。** これが現行契約からの最大の意味変更なので、契約上の明示を Step 2 で行う。

### 不採用案

- **`val_size` だけを 250 にする**: 上記のとおり、配備モデルが約1年古くなるか、学習行が足りなくなる。
- **合格基準をゆるめる（下限条件の撤廃、`min_independent_signal_cohorts` 引き下げ等）**:
  2026-11-15 の 6098.JP の再来になる。絶対ルール「実行可能シグナルの前に必ず KPI ゲート」の
  趣旨にも反する。
- **全銘柄プールで1本のゲートにする（銘柄横断評価）**: 標本は一気に増える。ただし今のゲートは
  銘柄別の「この銘柄のこのモデルは売買してよいか」という契約で、日次の HOLD 縮退もこれを前提に
  している。別の設計判断になるため本計画の範囲外とする（必要なら Phase 2 の cs ランカー側で扱う）。
- **holdout は60行のまま、`validation_years` を延ばす**: tuning と学習期間が増えるだけで、
  ゲートの判定標本は増えない。

## 影響範囲とコスト

### 学習回数（1銘柄あたり）

| | 現行 | 新方式（K=4） |
| --- | --- | --- |
| 学習するモデル | tuning 1 + final 1 = 2 | M_0 + M_1..M_4 + M_final = 6 |
| 相対コスト | 1.0x | 約3.0x |

- 週次再学習（`weekly-model-retrain.yml`、`timeout-minutes: 120`）は、直近5回で約15〜34分。
  単純に3倍すると45〜100分で、上限に近い。**Step 0 で実測し、超えるなら銘柄単位の並列化か
  K=3（約186行）への縮小を先に決める。**
- 日次の ephemeral フォールバック（保存モデルが使えない銘柄をその場で学習する経路。
  `main.py` → `phase1.train_ticker_bundle`、合計上限 `TRADER_EPHEMERAL_BUDGET_SECONDS=900`）も
  約3倍重くなる。予算超過の銘柄は failed HOLD に縮退するので、日次生成は止まらない
  （絶対ルール2は守られる）。ただし、契約変更の直後に週次再学習を手動実行しないと、その日は
  ほぼ全銘柄が HOLD になる。過去の契約変更（2026-11-15、2026-12-08）と同じ運用手順で吸収する。

### 必要行数

`phase1_training_min_rows` はおおよそ次の合計になる:
`train_min_rows(200) + purge + 内部検証(60) + purge + tuning(120) + embargo(H) + holdout(K×ブロック長≈250)`
で約650行。`validation_years=4`（約980行）に収まる。上場・データ開始が新しく約650行に満たない
銘柄は、現行と同じく `insufficient_rows_for_external_oos` → ゲート不成立 → HOLD になる。
Step 0 でユニバース50銘柄＋`curation_pool.yml` の候補の該当数を数える。

### 契約・互換性

- `gate_evidence_schema_version` を 1 → 2 に上げる。`holdout_model_is_persisted_final` は
  新方式では False になるため、代わりに `gate_evaluation_target: "walk_forward_recipe"` と
  ブロックごとの split 情報（`holdout_blocks[]`: 開始/終了日、学習プール終端、閾値、tuning 窓）を
  記録する。
- `model_store` の構造検証（`src/model_store.py` の `structural` 辞書）と
  `src/phase1.py` の gate evidence 構築を、schema 1 と 2 の両方を正しく検証するよう変更する。
  未知の schema は fail-closed（不変条件「古い/壊れた artifact は fail-closed」）。
- `gate_contract_sha256` が変わるため、反映直後は全銘柄が ephemeral candidate へ縮退する
  （`06_issues_and_backlog.md` の 2026-12-08 の注意書きと同じ）。
- `scripts/monthly_audit.py` / `scripts/stress_test.py` は `metrics_holdout` を読む。キー名は
  変えないが、期間が約250日に変わることをレポートに明記する。
- Phase 2（cs ランカー）・portfolio shadow には触らない。shadow 出力のバイト単位不変を
  `tests/` の既存 Phase 2 テストで確認する。
- `docs/` 配下に新しいファイルは追加しない（publish の `--exclude` 変更は不要）。

## 手順

### Step 0: オフライン実測（コード本体は変えない）

ローカル/手動ワークフロー上の試算スクリプトで、次の項目を測る。スクリプトはリポジトリに残さず、
結果の数字だけを本ファイルへ追記する。

1. 現行 50 銘柄について、新方式（K=4, 各約62行）のゲート結果を出す:
   合格数、`independent_signal_cohorts` の分布、ブートストラップ下限の分布。
2. **偽合格率の確認**: 各銘柄でラベル（`target_class` / 実行リターンの対応）を
   ブロック内でシャッフルした「中身のないモデル」を同じ手順で採点する。合格率が 10% を明確に
   下回ることを確認する（片側90%下限の設計どおりなら概ね ≤ 10%）。
3. **過去の失敗の再現確認**: 2026-11-15 時点のデータで 6098.JP を採点し、新方式では不合格に
   なることを確認する。
4. 1銘柄あたりの学習時間を、GitHub runner 相当の環境で計る。50銘柄の合計が週次 workflow の
   上限 120 分に対して 70% 以内に収まるかを見る。
5. 必要行数を満たさない銘柄の数（ユニバース＋プール候補）。

**判断ポイント（人間）**: 次のどちらかになる。

- (a) 合格銘柄が出て、偽合格率も低い → Step 1 へ進む。
- (b) 250日で採点しても 0/50 → 「ゲートが厳しすぎた」のではなく「今のモデルに銘柄別の優位性が
  ない」ことがはっきりする。この場合でも Step 1 以降を入れる価値はある（今後のモデル改善を
  正しく判定できる）。ただし、優先度をモデル改善側へ移すかを判断する。

### Step 1: 分割ロジックの実装（フラグの既定は OFF）

- `src/config.py`: `TRADER_GATE_HOLDOUT_MODE`（`single`=現行 / `walk_forward`）、
  `TRADER_GATE_HOLDOUT_BLOCKS`（既定 4）、`TRADER_GATE_HOLDOUT_BLOCK_ROWS`（既定 62）、
  `TRADER_GATE_TUNING_ROWS`（既定 120）を追加する。既定は `single` で、既存の挙動と
  gate contract は変わらない。
- `src/model.py`: `train_horizon_models` に walk-forward 分岐を追加する（M_0, M_1..M_K, M_final）。
  `phase1_training_min_rows` をモード別に計算する。
- `src/backtest.py`: ブロック単位の閾値選択とブロック連結 holdout の指標計算を追加する。
  既存の `_split_oos_for_thresholding` の非重複保証（行・実行窓）を、各ブロックで再利用する。
- テスト（`tests/` の素の Python スクリプト）:
  - 各ブロックで tuning 窓と採点ブロックの行・実行窓が重ならないこと。
  - M_k の学習プール終端 < B_k 開始 − purge であること（リーク防止）。
  - `single` モードの出力（gate evidence、閾値、`prob_up`）が変更前とバイト単位で一致すること。
  - 行数不足の銘柄が例外ではなくゲート不成立（→ HOLD）になること。

### Step 2: 契約・artifact・読み手の対応

- `gate_evidence_schema_version=2`、`gate_evaluation_target`、`holdout_blocks[]` を追加する。
- `src/model_store.py` / `src/phase1.py` の構造検証を schema 別にし、未知の schema は fail-closed にする。
- `monthly_audit.py` / `stress_test.py` / `docs/model_quality.json` の出力に holdout 期間（日数・
  ブロック数）を出す。
- `pipeline-safety-reviewer` サブエージェントで審査する（日次縮退、KPI ゲート、Phase 2 不変）。

### Step 3: 週次再学習の所要時間対策

- Step 0 の実測で上限の 70% を超える場合は、`scripts/weekly_model_retrain.py` の銘柄ループを
  プロセス並列化する（runner のコア数まで）。または K=3 に縮小する。どちらにするかは実測値で決める。
- ephemeral 予算 `TRADER_EPHEMERAL_BUDGET_SECONDS` は据え置く（超過は failed HOLD で安全側）。

### Step 4: 切り替え（人間が判断して手動で行う）

1. `TRADER_GATE_HOLDOUT_MODE=walk_forward` を Actions の env に設定する。
2. 直後に `weekly-model-retrain.yml` を手動実行し、保存モデルを新契約で作り直す。
3. 翌営業日の日次で、`signals` の `gate_passed` 件数、HOLD 縮退理由、ephemeral 縮退件数を確認する。
4. `06_issues_and_backlog.md` に決定記録（判定者: 人間）を追加する。
   `specification_document/01_backend_python.md` のゲート節を as-built に更新する。

**ロールバック**: env を `single` に戻して週次再学習を手動実行する。schema 1 の artifact 検証は
残してあるので、それで元に戻る。

## 完了条件

- Step 0 の数字（合格数、偽合格率、6098.JP 再現、学習時間、行数不足銘柄数）が本ファイルに記録されている。
- `single` モードで既存の全テストが通り、gate evidence と日次出力が変更前と一致する。
- `walk_forward` モードの artifact が `model_store` の検証を通り、未知の schema は fail-closed になる。
- 週次再学習が `timeout-minutes` の 70% 以内で完了する。
- 切り替え後の最初の営業日に、日次シグナル生成が成功している（縮退があってもログ付きで出力される）。

## Step 0 結果（2026-12-16 実施）

条件: `data/` の parquet（2026-12-15 まで）、現行 `BACKTEST_GATE_CONFIG`、`calibration_mode=none`、
ラベル triple_barrier（H=5）。walk-forward は K=4、ブロック長62行、tuning窓120行、embargo 5行。
ブロックごとに `_optimize_thresholds` で閾値を選び、`_simulate_strategy` のブロック別イベントを
`market_row_number` で合算してから、`_compute_metrics` → `attach_holdout_significance` →
`_evaluate_gate_rules` を通した。比較用の「現行」は `phase1.train_ticker_bundle` をそのまま実行した値。
試算スクリプトはリポジトリに残していない。

### 1. 合格数と標本

| 指標（50銘柄） | 現行（holdout 60行） | walk-forward（252行） |
| --- | --- | --- |
| ゲート合格 | 1（7751.JP） | 3（4063.JP, 7751.JP, 8766.JP） |
| holdout 平均日次純リターン > 0 | 21 | 26 |
| ブートストラップ下限 > 0 | 2 | 3 |
| Sharpe ≥ 0.2 | 19 | 18 |
| `independent_signal_cohorts` < 5 | 37 | 14 |
| `independent_signal_cohorts` 中央値 | 3 | 9.5 |
| 平均日次純リターンの中央値 | 0.000% | 0.000% |
| 下限条件を外した旧ルールでの合格 | 6 | 8 |

- walk-forward の不合格理由（重複あり）: 下限 ≤ 0 が47、CAGR < 3% が42、平均 < 0.01% が40、
  Sharpe < 0.2 が32、cohort < 5 が14。
- 4ブロックすべてで平均がプラスの銘柄は 0。プラスのブロック数の分布: 0個=17、1個=14、2個=12、3個=7。
- 現行の60行 holdout でプラスなのに、1年で見るとマイナスになる銘柄が7つあった。
- 合格した3銘柄も、1年間の round trip は6〜8回、平均日次純リターンは +0.016%〜+0.059%、
  下限は +0.002%〜+0.007%（ほぼ0）。
- 7751.JP は保存モデル（2026-12-12、0/50）では不合格だったが、2026-12-15 までのデータで学習し直すと
  現行方式でも合格した。週ごとの再学習だけで合否が入れ替わる水準にある。

### 2. 偽合格率（スコアをシャッフルした「中身のないモデル」）

各銘柄で、OOS スコアを採点対象区間内で無作為に並べ替えて、同じ手順（ブロック別の閾値選択を含む）で
6回ずつ採点した。

| | 合格 / 試行 | 率 |
| --- | --- | --- |
| walk-forward（252行） | 17 / 300 | 5.7% |
| 現行（60行） | 21 / 300 | 7.0% |

- どちらも設計上の上限（約10%）を下回る。ただし偏りがある。walk-forward の中身のないモデルの合格は
  6098.JP（4/6）と 8035.JP（3/6）に集中していた。上昇トレンドの強い銘柄では、ゲートが絶対リターン
  （`benchmark_basis=unavailable_same_basis`）で判定するため、ランダムな買いでも通りやすい。
- **50銘柄 × 5.7% ≒ 2.9銘柄。** walk-forward の合格3銘柄は、中身のないモデルを50銘柄で走らせたときに
  偶然通る数とほぼ同じ。8766.JP では中身のないモデルも 1/6 で合格している。
  **いまの合格は、ユニバース全体で見ると偶然と区別できない。**

### 3. 6098.JP の再現（データを 2026-11-13 で打ち切り）

| | 平均日次純リターン | 下限 | Sharpe | cohort | 判定 |
| --- | --- | --- | --- | --- | --- |
| 現行（60行） | +0.074% | −0.050% | 1.55 | 7 | 不合格（下限のみ。下限導入前のルールなら合格） |
| walk-forward（252行） | +0.046% | −0.009% | 1.07 | 18 | 不合格（下限のみ） |

どちらの方式でも、下限条件で止まる。中身のないモデルも 6098.JP では 4/6（walk-forward）通っており、
この銘柄はトレンドで合格しやすい代表例。

### 4. 学習時間

- 1銘柄あたりのモデル学習（LightGBM）は、6モデルでも合計約0.4秒しかかからない。コストのほとんどは
  ラベル生成（triple barrier）と閾値最適化（`_optimize_thresholds` は1回あたり約1,100通りの
  `_simulate_strategy` を回し、約11秒）。
- 現行の `train_ticker_bundle` は1銘柄あたり中央値21秒（4コアのコンテナで計測）。walk-forward は
  閾値最適化が1回から5回（4ブロック＋配備用）に増えるため、1銘柄あたり約65秒、約3倍と見積もる。
  直近の週次再学習の実績は15〜34分なので、増加分を足すと約55〜90分になり、上限120分の70%（84分）を
  超えうる。
- プロファイルでは、`_simulate_strategy` の `itertuples` が DataFrame の `attrs` を行ごとに
  deepcopy しており、閾値最適化の時間の大半を占めていた。ここを直すと、walk-forward の追加コストは
  大きく下がる見込み（Step 3 の第一候補）。

### 5. 行数不足

ユニバース50銘柄と、`curation_pool.yml` のうち parquet がある候補はすべて、直近4年で700行以上ある。
walk-forward の必要行数（約650行）で落ちる銘柄はない。

### Step 0 の結論

判断ポイントの (b) に近い。walk-forward で標本は増える（cohort 中央値 3 → 9.5）し、中身のない
モデルの合格率も 10% 未満に収まる。ただし、今のモデルでは合格が「偶然の数」を超えない。
ゲートを入れ替えても、実行可能シグナルが意味のある形で増える根拠にはならない。
