import clsx from "clsx";
import type {
  RawSignalTrackRecord,
  RawTrackRecordGroup,
  RawTrackRecordVerdict,
  Signal,
} from "../types";
import { actionLabel, changeTextClass } from "../lib/signal";
import Term from "./Term";

const VERDICT: Record<RawTrackRecordVerdict, { text: string; className: string }> = {
  positive: { text: "プラスと言える", className: "text-red-300" },
  negative: { text: "マイナスと言える", className: "text-blue-300" },
  inconclusive: { text: "偶然と区別できない", className: "text-slate-300" },
  insufficient: { text: "データ不足", className: "text-slate-500" },
};

function pct(v: number | null): string {
  if (v == null) return "—";
  return `${v >= 0 ? "+" : ""}${(v * 100).toFixed(2)}%`;
}

function rate(v: number | null): string {
  return v == null ? "—" : `${Math.round(v * 100)}%`;
}

function GroupLine({
  label,
  group,
}: {
  label: string;
  group: RawTrackRecordGroup | undefined;
}) {
  if (!group || group.verdict === "insufficient") {
    return (
      <div className="text-sm text-slate-500">
        <span className="text-slate-400">{label}:</span> まだデータが少ない
        {group ? `（${group.n_dates}日分・${group.n}件）` : ""}
      </div>
    );
  }
  const verdict = VERDICT[group.verdict];
  return (
    <div className="space-y-1 text-sm">
      <div className="text-slate-400">
        {label}（{group.n_dates}日分・{group.n}件）
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-slate-300">
        <span>
          平均{" "}
          <span className={clsx("font-semibold", changeTextClass(group.avg_excess))}>
            {pct(group.avg_excess)}
          </span>
          （<Term k="topix">TOPIX</Term>比）
        </span>
        <span>
          TOPIXに勝った割合 <span className="font-semibold">{rate(group.excess_win_rate)}</span>
        </span>
        <span>
          <Term k="chance_check">偶然との区別</Term>:{" "}
          <span className={clsx("font-semibold", verdict.className)}>{verdict.text}</span>
        </span>
      </div>
    </div>
  );
}

/** 成績テスト前の判断が過去に出たあと、実際どうなったか(表示専用)。 */
export default function RawTrackRecord({
  record,
  ticker,
  signal,
}: {
  record: RawSignalTrackRecord | null;
  ticker: string;
  signal: Signal;
}) {
  if (!record?.available) return null;
  const judgment = signal.raw_action ?? signal.action;
  const pooled = record.by_action?.[judgment];
  if (!pooled) return null;
  const own = record.by_ticker?.[ticker]?.[judgment];
  const days = record.horizon_days ?? 5;

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900 p-4">
      <h3 className="mb-1 text-sm font-semibold text-slate-200">この判断の実績</h3>
      <p className="mb-3 text-xs text-slate-400">
        <Term k="raw_judgment">AIの素の判断</Term>が「{actionLabel(judgment)}」だったあと、
        {days}営業日でどうなったか
      </p>
      <div className="space-y-3">
        <GroupLine label="全銘柄" group={pooled} />
        <GroupLine label="この銘柄" group={own} />
      </div>
      <p className="mt-3 text-xs text-slate-500">
        {record.window_start && record.window_end
          ? `${record.window_start}〜${record.window_end}の実績。`
          : ""}
        成績テスト前の判断なので、実際の売買シグナルの成績とは別です。
      </p>
    </div>
  );
}
