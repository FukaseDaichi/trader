# 判断ごとの実績をダッシュボードに表示する（「やや買い」の中身を数字で見せる）

作成日: 2026-12-16 JST
状態: 実装済み（ブランチ `claude/elegant-keller-013oph`、main 未マージ）。main へのマージ後に本ファイルを削除する

## 目的

ダッシュボードで「やや買い」「様子見」などを表示するときに、**その判断が過去に出たあと、実際にどうなったか**
（勝率・平均リターン・偶然と区別できるか）を並べて出す。

現状は、成績テスト（KPI ゲート）に落ちた銘柄では「AIの素の予測は『やや買い』寄りですが…様子見にしています」
（`web/src/components/SignalNarrative.tsx`）と表示している。運用者からは「言い方をぼかして逃げている」ように
見えている。言い方を変えるのではなく、数字をそのまま見せて、信じてよいかを運用者が判断できるようにする。

**表示だけの変更。** シグナル・KPI ゲート・通知・DB の書き込み・Phase 2 shadow の出力は一切変えない。

## 背景（2026-12-16 時点の実測）

Neon（読み取り専用）で `signals` の生判断（`raw_action`、ゲート前）と `market_outcomes`
（`next_session_open_to_close_v2`、H=5、TOPIX 同一基準の `excess_ret`）を突き合わせた。
期間は 2026-07-28〜。分割未調整の異常値を避けるため、|realized_ret| < 50% の行だけを使った。

| 生判断 | 件数 | 日数 | 5日平均リターン | 勝率 | 対TOPIX超過の平均 | 超過の勝率 |
| --- | --- | --- | --- | --- | --- | --- |
| BUY | 141 | 63 | +0.21% | 54.6% | +0.18% | 48.9% |
| MILD_BUY | 572 | 81 | **−0.58%** | 44.1% | **−0.39%** | 43.9% |
| HOLD | 3,136 | 84 | −0.02% | 49.6% | +0.26% | 52.4% |
| MILD_SELL | 298 | 76 | −0.19% | 51.3% | +0.42% | 54.0% |
| SELL | 248 | 69 | −0.83% | 46.4% | +0.05% | 54.0% |

- 生判断の「やや買い」は、この期間では「様子見」より成績が悪い。ゲートが止めていたことは結果的に正しかった。
  いまの表示では、この事実が運用者に見えていない。
- 銘柄別に見ると、買い寄りの件数は 0〜67 件と偏りが大きい（46銘柄中、20件以上は11銘柄だけ）。
  銘柄別の数字は多くが「データ不足」になるので、**全銘柄合算の数字を主**にし、銘柄別は件数が足りるときだけ添える。
- 2026-12-16 の決定記録（`specification_document/06_issues_and_backlog.md`）で、モデル改良は打ち切り、
  HOLD 継続と判断した。この表示は、その判断を毎日の画面でも確かめられるようにする位置づけ。

## 方針

### 採用: 決済バッチで集計 JSON を作り、画面は任意契約として読む

- **データ源**: DB の `signals`（`raw_action`、なければ `action`）× `market_outcomes`（H=5、現行の契約版、
  `excess_ret` が NULL でない行）。結合キーは `(ticker, as_of_date = market_as_of_date)`。
  HOLD を含む全銘柄・全営業日が決済済みなので、件数を確保できる。
- **書き手**: `scripts/settle_market_outcomes.py` の決済が終わったあとに、新しい関数
  `dashboard.export_raw_signal_track_record()` を呼ぶ。`daily-preopen-core.yml` / `daily-preopen-retry.yml` は、
  すでにこのスクリプトを実行している。既存の `export_signal_outcomes_recent()` と同じ縮退規約に従う:
  DB が無効または到達不能なら、既存ファイルを残す（無ければ `available: false` を書く）。例外は外へ出さない。
- **出力**: `docs/raw_signal_track_record.json`（新規）。
  - `available`, `generated_at`, `window_start`, `window_end`, `horizon_days: 5`, `contract_version`,
    `benchmark_basis`
  - `by_action`: `BUY` / `MILD_BUY` / `HOLD` / `MILD_SELL` / `SELL` ごとに `n`, `n_dates`, `win_rate`,
    `avg_ret`, `avg_excess`, `excess_win_rate`, `verdict`
  - `by_ticker`: 銘柄 → 生判断ごとに同じ項目。`n_dates < 20` のときは数値を出さず `verdict: "insufficient"` にする
- **「偶然と区別できるか」の判定（`verdict`）**: 同じ日の行を先に平均して日次系列にし（同日の銘柄間の相関を
  除くため）、`backtest._block_bootstrap_mean_lower_bound`（block = 5 日、片側 90%）を上側・下側の両方に使う。
  - 下限 > 0 → `"positive"`（プラスと言える）
  - 上限 < 0 → `"negative"`（マイナスと言える）
  - それ以外 → `"inconclusive"`（偶然と区別できない）
  - 日数 < 20 → `"insufficient"`（データ不足）
  既存のゲートと同じ道具を使うので、新しい統計手法は持ち込まない。
- **異常値の扱い**: 分割を跨いで決済された行（例: 6861.JP の 2026-11 の 2 行）が残っている。
  集計時は |realized_ret| ≥ 50% の行を除外し、除外件数を `excluded_outliers` として出す。
  元データの修正は別件（06 の観察項目へ）。

### 画面

- **銘柄詳細**（`StockDetailContent.tsx` / `SignalNarrative.tsx`）: 「AIのひとこと」の下に「この判断の実績」を出す。
  - 1行目（全銘柄合算）: 「AIが『やや買い』と判断したあと5日間: 平均 −0.39%（TOPIX比）、勝ち 44%、
    偶然との区別: マイナスと言える（81日・572件、2026-07-28〜）」
  - 2行目（この銘柄だけ）: 件数が足りるときだけ表示する。足りなければ「この銘柄ではまだデータが少ない」。
  - 対象は生判断（`raw_action`）。ゲートを通過した実行可能シグナルの成績は、既存の `PerformanceCard` 側にある。
    「ゲート前の判断の実績」だと分かる文言にする。
- **ホーム**: 変更しない（ヒーロー掲載条件 `gate_passed && action !== "HOLD"` も変えない）。
- 色は既存規約に従う: プラス=赤系、マイナス=青系。緑は使わない（健全性専用）。
- 用語ツールチップを `lib/glossary.ts` に追加する（「偶然との区別」「TOPIX比」）。
- 任意契約として読む: ファイル欠損、`available: false`、型ガード不合格のときはセクションを非表示にする。

### 不採用案

- **`docs/state.json` の履歴から計算する**: `MAX_HISTORY_DAYS = 30` で約30日しかなく、件数が足りない。
- **`tickers/{code}.json` に埋め込む**: 日次の `export_dashboard_data()` が DB に依存するようになる。
  DB 障害がダッシュボード全体の出力に波及しうる。
- **KPI ゲートの holdout 指標（`gate_evidence.metrics_holdout`）を見せる**: 閾値を当てた模擬売買の60日分で、
  画面に出ている生判断そのものの実績ではない。運用者の疑問（「やや買い」は当たるのか）に直接答えない。
- **言い方だけ変える（「やや買い」を「弱い買い寄り（未検証）」に改名する等）**: 数字がないままでは、
  ぼかしている印象は変わらない。

## 守る不変条件

- 日次シグナル生成を止めない: 新しい集計は決済スクリプトの末尾で best-effort。失敗はログを出してスキップする。
- KPI ゲート・`action`・通知・DB 書き込みは不変。Phase 2 shadow の出力はバイト単位で不変。
- `docs/` に新しいファイルを追加するので、`daily-publish-dashboard.yml` の `--exclude` に
  `raw_signal_track_record.json` を追加する（`tests/test_publish_workflow.py` の対象にも入っていることを確認する）。
- 赤=上昇、青=下落。

## 手順

1. `src/db.py`: `fetch_raw_signal_outcome_rows(conn, horizon_days=5, history_days=180)` を追加する（読み取りのみ）。
2. `src/dashboard.py`: `export_raw_signal_track_record()` を追加する。集計は純関数
   `build_raw_signal_track_record(rows)` に分け、DB なしでテストできるようにする。
3. `scripts/settle_market_outcomes.py`: 決済後に 2. を呼ぶ（try/except で包む）。
4. `.github/workflows/daily-publish-dashboard.yml`: `--exclude 'raw_signal_track_record.json'` を追加する。
5. `web/`: 型と型ガード、`SignalNarrative` の下に実績表示、用語2つを追加する。
6. テスト（`tests/` の素の Python スクリプト）:
   - 集計の純関数: 件数、平均、勝率、`verdict` の4分岐、異常値除外、`insufficient` の閾値。
   - DB 無効・到達不能で例外を出さず、既存ファイルを残すこと。
   - publish の `--exclude` に含まれていること。
7. `pipeline-safety-reviewer` で審査する。
8. 仕様更新: `specification_document/02_frontend_web.md` のデータ取得表と画面構成、
   `specification_document/05_cross_cutting.md` の docs 出力一覧（該当節があれば）。

## 完了条件

- 銘柄詳細で、今日の生判断に対する「全銘柄合算の実績」が表示される。件数が足りる銘柄は銘柄別の実績も表示される。
- 2026-12-16 時点のデータで、`MILD_BUY` の合算が上の表とおおむね一致する（集計条件の差は説明できる範囲）。
- DB を落とした状態で決済スクリプトと日次処理が成功し、画面はセクション非表示に縮退する。
- シグナル・ゲート・通知・Phase 2 の出力が変更前と一致する（既存テストが全て通る）。
