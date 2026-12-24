"use client";

import { useId } from "react";
import { Award, BriefcaseBusiness, Check, Crown, Star, type LucideIcon } from "lucide-react";

/** Tanlanadigan lavozimlar. Yangi lavozim kerak bo'lsa — shu ro'yxatga qo'shiladi. */
const POSITIONS: { value: string; icon: LucideIcon }[] = [
  { value: "Bo'lim boshlig'i",    icon: Crown },
  { value: "Bosh mutaxassis",     icon: Award },
  { value: "Yetakchi mutaxassis", icon: Star },
];

// Bazada apostrof (' ‘ ’ ʻ `) va katta-kichik harf turlicha yozilgan bo'lishi mumkin
export const normPosition = (s: string) => s.toLowerCase().replace(/[‘’ʻʼ`´]/g, "'").replace(/\s+/g, " ").trim();
const norm = normPosition;

/** Lavozim tanlash. `current` — xodimning bazadagi lavozimi: ro'yxatda bo'lmasa (masalan,
 *  Direktor), u ham variant sifatida ko'rinadi — boshqa maydon tahrirlanganda yo'qolib qolmaydi. */
export default function PositionPicker({ value, current, onChange }: {
  value: string; current: string; onChange: (v: string) => void;
}) {
  const name = useId();
  const known = POSITIONS.some(p => norm(p.value) === norm(current));
  const options = current.trim() && !known ? [{ value: current, icon: BriefcaseBusiness }, ...POSITIONS] : POSITIONS;

  return (
    <fieldset>
      <legend className="text-xs font-bold mb-2" style={{ color: "#91929E" }}>Lavozimi *</legend>
      <div className="flex flex-col gap-2">
        {options.map(({ value: v, icon: Icon }) => {
          const on = norm(v) === norm(value);
          const isCurrent = norm(v) === norm(current);
          return (
            <label key={v}
              className="flex items-center gap-3 px-3 py-2.5 cursor-pointer focus-within:ring-2 focus-within:ring-[#3F8CFF]/40"
              style={{ background: on ? "#EAF2FF" : "#F4F9FD", borderRadius: 12, border: `1.5px solid ${on ? "#3F8CFF" : "#EEF2FF"}` }}>
              <input type="radio" name={name} value={v} checked={on} onChange={() => onChange(v)} className="sr-only" />
              <span className="w-8 h-8 flex items-center justify-center flex-shrink-0"
                style={{ background: on ? "#3F8CFF" : "#FFFFFF", borderRadius: 9 }}>
                <Icon size={16} style={{ color: on ? "#FFFFFF" : "#7D8592" }} />
              </span>
              <span className="flex-1 min-w-0 text-sm font-bold" style={{ color: on ? "#1F66E5" : "#0A1629" }}>{v}</span>
              {isCurrent && (
                <span className="text-[11px] font-bold px-2 py-1 flex-shrink-0" style={{ background: "#FFFFFF", color: "#5B6475", borderRadius: 7 }}>
                  Hozirgi
                </span>
              )}
              <Check size={17} className="flex-shrink-0" style={{ color: "#3F8CFF", visibility: on ? "visible" : "hidden" }} />
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}
