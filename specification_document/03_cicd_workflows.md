# GitHub Actions仕様

更新日: 2026-11-14 JST

## ワークフロー一覧

| Workflow | ファイル | JST | 主処理 | commit対象 |
|---|---|---:|---|---|
| Daily Ticker Curation | `daily-ticker-curation.yml` | 平日 00:07 | 候補warmup → テクニカルscreen → Claude技術分析 → 決定論merge | `tickers.yml`, `data/`, `docs/curation/` |
| Daily Preopen Core | `daily-preopen-core.yml` | 平日 01:07 | マクロ更新 → `main.py` → 実現結果決済 → ドリフトチェック | `data/`, `docs/` |
| Daily Preopen Retry | `daily-preopen-retry.yml` | 平日 01:27/01:47 | 当日未更新ならマクロ更新 → core同等envで `main.py` → 実現結果決済 | `data/`, `docs/` |
| Daily Publish Dashboard | `daily-publish-dashboard.yml` | core/retry成功後 | Next.js 静的ビルドを `docs/` へ同期 | `docs/` |
| Daily Watchdog | `daily-watchdog.yml` | 平日 12:30 | 成果物の鮮度・完全性 + ドリフト検証。失敗/ドリフト時に GitHub Issue 起票 | なし |
| Weekly Fundamental & Report | `weekly-fundamental-report.yml` | 土曜 07:00 | テクニカル更新 → マクロagent → ファンダagent → **[隔週]プールagent＋決定論merge** → 週次レポートagent → レポートURL通知 → **週間実績サマリ通知** | `reports/`, `docs/curation/`, `curation_pool.yml` |
| Weekly Model Retrain | `weekly-model-retrain.yml` | 土曜 08:00 | マクロ更新 → universe選定(report) → **Phase 1 実学習・版登録** → **Phase 2 CS再学習** → **shadow検証レポート** | `data/models/`, `docs/weekly_retrain_report.json`, `docs/cs_model_quality.json`, `docs/portfolio_backtest.json`, `docs/portfolio_shadow_report.json` |
| Weekly Universe Refresh | `weekly-universe-refresh.yml` | 日曜 07:00 | ユニバーススナップショット | `docs/universe_refresh_report.json` |
| Monthly Calendar Sync | `monthly-calendar-sync.yml` | 毎月1日 09:15 | JPX休日キャッシュ更新 | `data/jpx_holidays.json` |
| Monthly Full Audit | `monthly-full-audit.yml` | 第1日曜 09:00（cron は毎週日曜、1〜7日以外はガードでスキップ） | KPI月次監査 | `docs/monthly_audit.json` |
| Nightly Rotating Refresh | `nightly-rotating-refresh.yml` | 平日 16:37 | 銘柄をバケット分割して更新 | `data/`, `docs/rotating_refresh_report.json` |
| Quarterly Stress Test | `quarterly-stress-test.yml` | 四半期初日 10:00 | 高コスト前提 KPI 評価 | `docs/stress_test_report.json` |
| Manual DB Migrate | `manual-db-migrate.yml` | 手動（`workflow_dispatch`） | `migrations/*.sql` を冪等適用（`dry_run` でプレビュー） | なし（DB のみ） |
| CI Tests | `ci-tests.yml` | code/workflow変更のpush・pull request、手動 | Pythonの全`tests/test_*.py`をplain scriptとして実行 + frontend lint・本番静的ビルド | なし |
| Dependabot Auto-merge | `dependabot-auto-merge.yml` | `CI Tests` 完了時（`workflow_run`） | Dependabot の uv/npm minor・patch PR を CI 成功後に squash merge | なし（PR merge のみ） |

## 定期実行の遅延と予定時刻

GitHub の `schedule` は高負荷時に遅れる（公式ドキュメントに明記。毎時0分が特に混む）。このリポジトリの実績（2026-09-16〜11-14、schedule 実行300件）では全件が遅れて起動し、最短98分。`created_at` と `run_started_at` は一致しており、遅れはランナー待ちではなく起動そのもの。遅れは週ごとに伸び（全workflow中央値 9月中旬127分 → 11月第2週358分）、UTC昼（03:30/10:30 UTC枠）は6〜10時間、21:00〜23:00 UTC枠は2.5〜6時間だった。旧06:00 JSTのcoreは 11/4〜11/13 に 09:39〜12:19 JST に起動し、寄付き後にシグナルが出ていた。

このため日次系は次のルールで予定時刻を置く（2026-11-14 前倒し）。

- curation / core / retry は **JST 00:00 以降で最も早い枠**。各 workflow は `TZ=Asia/Tokyo date` で実行日を決めるため、日付をまたぐ前（前日夜）に置くと実行日が前営業日になる。cron の曜日（`0-4` UTC = 月〜金 JST）は旧時刻と同じ。
- curation → core は1時間、core → retry は20/40分空ける（実績では起動順は保たれ、間隔は縮む）。
- 分は0を避ける（`:07` など）。
- nightly rotating refresh は 16:00 JST（未確定足カットオフ）後の16:37 JST。旧19:30 JSTのままだと実起動（03:00 JST前後）が新しい core と重なり、同じ `data/` parquet を両方が更新して push の rebase が衝突しうるため。
- 前倒しは遅れの「上限」を変えない。core 枠の遅れが旧枠の最大（380分）程度なら 07:30 JST 前後に終わるが、UTC昼並み（最大625分）に伸びれば寄付き後になる。寄付き前を保証するには外部スケジューラから `workflow_dispatch` を叩く必要がある。

## 日次処理

`daily-ticker-curation` / `daily-preopen-core` / `daily-preopen-retry` / `daily-watchdog` は `scripts/jpx_calendar.py is-open` で JPX 営業日を確認し、休場日はスキップします。

`daily-preopen-core` のステップ順（Phase 0〜3 を含む現行）:

1. `scripts/update_macro_snapshots.py --as-of <today>`: マクロ系列取得 → `data/macro/macro_panel.parquet` 更新 + `macro_snapshots` upsert（失敗しても続行）
2. `main.py`: 日次シグナル + Phase 2 snapshot + 通知 + DB write-through + ダッシュボード出力。`DATABASE_URL` / LINE secrets / `TRADER_PORTFOLIO_*` などの env はこのステップに集約
3. `scripts/settle_outcomes.py --as-of <today> --refill-benchmark`: 翌営業日寄付き→1/5/10営業日目終値の実現結果 + settle当日分の実績JSON再エクスポート（失敗はwarningで続行）。決済時にマクロパネルの`topix_open`→`topix`で同一basis TOPIX benchmarkをインライン計算し、`--refill-benchmark` はv2の`benchmark_ret`未設定行を冪等補填する
4. `scripts/settle_market_outcomes.py --lookback-days 90`（`continue-on-error`、`timeout-minutes: 5`）: 評価専用の `market_outcomes` へ HOLD を含む全予測銘柄の実現リターンを追加。既存の決済とは別プロセスで、常に exit 0
5. `scripts/drift_check.py --as-of <today> || true`: `main.py`と同じlabel/horizon/calibration/macro envでactive schema v3のruntime契約・manifestを検証してから`docs/drift_report.json`を出力。不整合は旧モデルを評価せずunavailableへfail-closeする
6. `.github/scripts/commit-and-push.sh` で commit/push

`daily-preopen-retry` は `scripts/run_guard.py needs-core-run`（`docs/state.json` の当日エントリ確認）で冪等化。当日分がなければ、マクロ更新 → core と同じ Phase 0/1/2/3 env で `main.py` → `settle_outcomes.py --refill-benchmark`（同一basis TOPIX benchmarkの冪等補填を含む）→ `settle_market_outcomes.py` を実行し、DB台帳・Phase 2 snapshot・実現結果まで同日中に回復させます。マクロ更新と決済は core と同様に best-effort で、失敗しても日次シグナル公開を止めません。`daily-ticker-curation` は `scripts/curation_guard.py needs-run` で冪等化。

`daily-watchdog` は鮮度・完全性チェック（`scripts/workflow_watchdog.py`）に加え、日次ループ内でHOLDへ縮退した銘柄処理失敗・outbox滞留/dead letter・ドリフトを検知し、失敗時に GitHub Issue を起票します。ドリフト Issue は open な「Model drift detected」が既にあれば新規起票せず、その Issue に当日分をコメントします（同日の再実行では重複コメントしない）。

## 週次処理

- **weekly-model-retrain（土曜 08:00）**: `weekly_model_retrain.py` が一意versionをstagingへ作り、銘柄別exact-candidate OOS証跡、schema v3 manifest/checksum、全対象coverageを検証する。合格時だけimmutable directoryをpromoteして`active_model.json`をatomic更新し、`model_registry`へ登録する（DB失敗はregistry eventをoutboxへ待避）。候補却下時は前activeを維持する。続いて`weekly_cross_section_retrain.py`がCSモデルを学習し、v2非重複・往復コスト後ポートフォリオバックテストとKPIゲートを`docs/cs_model_quality.json` / `docs/portfolio_backtest.json`へ出力する。最後に`portfolio_shadow_report.py`がsignal-linked Phase 1予測とsnapshot exact-version Phase 2予測を比較し、`active_readiness`を`docs/portfolio_shadow_report.json`へ出力する
- **weekly-fundamental-report（土曜 07:00）**: テクニカル更新 → Claude のマクロ/ファンダ agent → **隔週（14日）の pool refresh**（cadence ガード → `/jp-stock-pool-screen` → 決定論 `curation_pool_merge.py` が候補母集団 `curation_pool.yml` を更新。いずれも `continue-on-error: true` で週次本体を巻き込まない）→ レポートライター agent → commit（`reports` / `docs/curation` / `curation_pool.yml`）→ `curation_notify.py` でレポート URL を LINE 通知 → 隔週 `curation_pool_notify.py` でプール変更を通知 → `weekly_performance_notify.py` で週間実績サマリを LINE 通知（DB 不通・実績ゼロは no-op）。詳細は `ai_ticker_curation/07_pool_refresh.md`

## 依存関係の更新

`.github/dependabot.yml` が uv（`/`）・npm（`/web`）・GitHub Actions の更新 PR を毎週土曜 12:00 JST に作る（weekly retrain の後、月曜 pre-open 前に週末を挟む時刻）。minor/patch はエコシステムごとに1本の group PR、major は個別 PR。

`dependabot-auto-merge.yml` は `CI Tests` の `workflow_run` 完了で起動し、次をすべて満たす PR だけを `gh pr merge --squash --match-head-commit` で merge する。満たさないものはスキップして open のまま残す（手動レビュー）。

- 作成者が `dependabot[bot]` で、CI の結論が `success`
- ブランチが `dependabot/uv/*` か `dependabot/npm_and_yarn/*`（GitHub Actions の更新は `.github/workflows/` を変更し、`GITHUB_TOKEN` では merge できないため手動。merge したら下の Action 版表も更新する）
- どの依存も major 更新でない。判定は `.github/scripts/dependabot_bump_kind.py`（main のコピーを sparse checkout して実行）: コミットメッセージの `update-type` があればそれを使い、無い依存（`Update X requirement from >=3.3.6 to >=3.3.8` のような下限更新 PR）は本文の「from 旧 to 新」を比較する。新版が `dependency-version` と一致し、単一の版指定で、メジャー番号（0.x はマイナー番号）が同じときだけ非 major。判定できないもの（範囲指定・プレリリース・版が読めない等）は手動に残す。回帰ガードは `tests/test_dependabot_bump_kind.py`
- PR の head が CI で検証したコミットのまま

branch protection / required status checks は使わない。required checks は日次パイプラインの `main` への直接 push も拒否するため、`workflow_run` 側で CI 結果を見る方式にしている。PR の merge は `GITHUB_TOKEN` で行うので、merge 後の `main` への push で `CI Tests` は再実行されない。

## publishの同期仕様

publish workflow は `docs/dashboard_index.json` と `docs/tickers/` を `web/public/` へコピー → `npm ci` → `npm run build:prod` → `web/out/` を `docs/` へ `rsync --delete` します。

rsync の `--exclude` リストには、パイプラインが `docs/` 直下に書く**すべての**データ JSON（`state.json`、`backtest_report.json`、`performance_summary.json`、`performance_detail.json`、`signal_outcomes_recent.json`、`raw_signal_track_record.json`、`model_quality.json`、`drift_report.json`、`portfolio_latest.json`、`portfolio_backtest.json`、`portfolio_shadow_report.json`、`cs_model_quality.json`、監査系レポート、`curation/`、`CNAME`、`.nojekyll` 等）が登録されています。

**重要**: `docs/` 直下に新しいデータファイルを追加する場合は、必ずこの exclude リストにも追加すること。漏れると次回 publish で削除されます。`tests/test_publish_workflow.py` がコード側の出力と exclude リストの整合を再発防止ガードとして検査します。

## 権限と排他

workflowが直接使うJavaScript ActionはNode 24対応版に統一しています。

| Action | 使用版 | Action実行ランタイム |
|---|---|---|
| `actions/checkout` | `v6` | Node 24 |
| `actions/setup-node` | `v6` | Node 24（`node-version: "22"`はフロントエンド実行環境の指定で別物） |
| `astral-sh/setup-uv` | `v8.3.2` | Node 24 |

GitHub-hosted `ubuntu-latest` を前提とします。self-hosted runnerへ移す場合は、Node 24 Actionに必要なActions Runner `v2.327.1` 以上を使います。

書き込み系 workflow は `contents: write`、watchdog は `contents: read` + `issues: write`、`manual-db-migrate` と `ci-tests` は `contents: read` のみ（commit/pushしない）。日次 core/retry は concurrency group `daily-core-main` で直列化、publish は `daily-publish-main`、キュレーション系は `daily-curation-main` / `weekly-fundamental-main`。`ci-tests` はref単位で旧実行をcancelし、`docs/`・`data/`・`reports/`だけのbot更新では起動しません。

commit/push は `.github/scripts/commit-and-push.sh` に集約（upstream より先行する既存ローカルコミットがあれば中断 → index をリセットして指定パスのみ `git add -A` → commit → `git pull --rebase --autostash` → push 最大 3 回リトライ、差分なしは正常終了）。

## 現行制約

- Claude agent の細粒度ツール制限は workflow の `claude_args` と `.claude/settings.local.json` による補助で、最終的な不可逆変更は決定論スクリプトと commit helper が担保
