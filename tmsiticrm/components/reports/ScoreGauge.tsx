export interface ScoreItem { label: string; ball: number | null; max_ball: number; }

/** Baholash gauge (dumaloq). labelClass — yozuvni ekran o'lchamiga qarab yashirish uchun. */
export default function ScoreGauge({ item, size = 110, compact = false, labelClass = "" }: {
  item: ScoreItem; size?: number; compact?: boolean; labelClass?: string;
}) {
  const stroke = compact ? 6 : 9, r = (size - stroke) / 2, c = 2 * Math.PI * r;
  const val = item.ball ?? 0;
  const pct = item.max_ball ? Math.min(val / item.max_ball, 1) : 0;
  const color = pct >= 0.8 ? "#00C48C" : pct >= 0.5 ? "#FFBD21" : "#FF5C5C";
  return (
    <div className="flex flex-col items-center gap-1.5 flex-1" style={{ minWidth: size + 20 }}>
      <div className="relative" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="-rotate-90">
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#F0F3F8" strokeWidth={stroke} />
          {item.ball != null && (
            <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth={stroke}
              strokeDasharray={`${c * pct} ${c}`} strokeLinecap="round" />
          )}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center leading-none">
          <span className={compact ? "font-bold text-sm" : "font-bold text-xl"} style={{ color: item.ball != null ? "#0A1629" : "#C4CBD6" }}>
            {item.ball != null ? item.ball : "—"}
          </span>
          <span className="text-[9px] mt-0.5" style={{ color: "#A8B0BD" }}>/{item.max_ball}</span>
        </div>
      </div>
      <p className={`${compact ? "text-[10px] font-bold text-center leading-tight" : "text-xs font-bold text-center"} ${labelClass}`} style={{ color: "#0A1629" }}>{item.label}</p>
      {!compact && <p className="text-[10px]" style={{ color: "#91929E" }}>Maksimal ball: {item.max_ball}</p>}
    </div>
  );
}
