"use client";

import { useState, useEffect } from "react";
import { BarChart3, FileBarChart2 } from "lucide-react";
import HisobotlarView from "@/components/reports/HisobotlarView";
import OylikHisobotView from "@/components/reports/OylikHisobotView";

type Tab = "hisobotlar" | "oylik";

const TABS: { key: Tab; label: string; icon: typeof BarChart3 }[] = [
  { key: "hisobotlar", label: "Hisobotlar",    icon: BarChart3 },
  { key: "oylik",      label: "Oylik hisobot", icon: FileBarChart2 },
];

export default function KadrHisobotlarTabs() {
  const [tab, setTab] = useState<Tab>("hisobotlar");

  // ?tab=oylik — sahifa yangilanganda tanlangan tab saqlanadi
  useEffect(() => {
    const t = new URLSearchParams(window.location.search).get("tab");
    if (t === "oylik" || t === "hisobotlar") setTab(t);
  }, []);

  function choose(t: Tab) {
    setTab(t);
    const url = new URL(window.location.href);
    url.searchParams.set("tab", t);
    window.history.replaceState(null, "", url.toString());
  }

  const tabs = (
    <div className="flex items-center gap-1 p-1 mb-5 w-fit"
      style={{ background: "#FFFFFF", borderRadius: 14, boxShadow: "0px 6px 58px rgba(196,203,214,0.103611)" }}>
      {TABS.map(({ key, label, icon: Icon }) => {
        const active = tab === key;
        return (
          <button key={key} onClick={() => choose(key)}
            className="flex items-center gap-2 px-4 py-2.5 text-sm font-bold transition-colors"
            style={{
              background: active ? "#FF8C42" : "transparent",
              color: active ? "#FFFFFF" : "#7D8592",
              borderRadius: 11,
            }}>
            <Icon size={16} /> {label}
          </button>
        );
      })}
    </div>
  );

  return tab === "hisobotlar"
    ? <HisobotlarView readOnly topSlot={tabs} />
    : <OylikHisobotView topSlot={tabs} />;
}
