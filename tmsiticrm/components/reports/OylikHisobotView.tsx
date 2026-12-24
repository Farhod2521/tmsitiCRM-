"use client";

import { useState, useEffect, useMemo, type ReactNode } from "react";
import Header from "@/components/layout/Header";
import { apiFetch } from "@/lib/api";
import {
  BriefcaseBusiness, Building2, CalendarCheck2, CheckCircle2, ChevronDown, ChevronLeft, ChevronRight,
  ClipboardCheck, FileSpreadsheet, Loader2, RotateCcw, Send, Users, XCircle, type LucideIcon,
} from "lucide-react";
import MonthlyReportModal from "@/components/reports/MonthlyReportModal";
import MonthlyTableModal from "@/components/reports/MonthlyTableModal";
import TelegramMissingModal from "@/components/reports/TelegramMissingModal";
import SubmissionRow, { ROW_GRID, type SubmissionEmployee } from "@/components/reports/SubmissionRow";

const MON_NAMES = [
  "Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun",
  "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr",
];
const CARD = { background: "#FFFFFF", borderRadius: 18, boxShadow: "0px 6px 24px rgba(120,140,180,0.12)" };
const FIELD = { border: "1px solid #D5DFEC", borderRadius: 12, height: 44, background: "#FFFFFF" };

interface Submissions {
  year: number; month: number; period_label: string; is_future: boolean;
  total: number; submitted: number; missing: number;
  departments: { id: number; name: string; employees: SubmissionEmployee[] }[];
}

function FilterSelect({ label, icon: Icon, value, onChange, options }: {
  label: string; icon: LucideIcon; value: string; onChange: (v: string) => void;
  options: { value: string; label: string }[];
}) {
  const active = value !== "";
  return (
    <label className="block min-w-0">
      <span className="block text-xs font-bold mb-1.5" style={{ color: "#3D4557" }}>{label}</span>
      <span className="relative flex items-center" style={{ ...FIELD, ...(active ? { border: "1px solid #3F8CFF", background: "#F0F6FF" } : {}) }}>
        <Icon size={18} className="absolute left-3 pointer-events-none" style={{ color: active ? "#1F66E5" : "#5B6475" }} />
        <select value={value} onChange={e => onChange(e.target.value)}
          className="w-full h-full pl-10 pr-9 text-sm truncate bg-transparent appearance-none cursor-pointer"
          style={{ color: "#0A1629", fontWeight: active ? 700 : 400, borderRadius: 12 }}>
          <option value="">Barchasi</option>
          {options.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <ChevronDown size={16} className="absolute right-3 pointer-events-none" style={{ color: "#5B6475" }} />
      </span>
    </label>
  );
}

function StatPill({ icon: Icon, label, value, color, bg }: {
  icon: LucideIcon; label: string; value: number; color: string; bg: string;
}) {
  return (
    <span className="inline-flex items-center gap-2 px-3.5 py-2 text-xs" style={{ background: bg, color: "#3D4557", borderRadius: 18 }}>
      <Icon size={16} style={{ color }} /> {label}: <b className="text-sm" style={{ color }}>{value}</b>
    </span>
  );
}

export default function OylikHisobotView({ topSlot }: { topSlot?: ReactNode } = {}) {
  const now = new Date();
  const [year, setYear]   = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [loaded, setLoaded] = useState<Submissions | null>(null);
  const [failed, setFailed] = useState<{ key: string; message: string } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [dept, setDept] = useState("");
  const [position, setPosition] = useState("");
  const [status, setStatus] = useState("");
  const [openRow, setOpenRow] = useState<number | null>(null);
  const [reportTarget, setReportTarget] = useState<number | null>(null);
  const [showTable, setShowTable] = useState(false);
  const [showTelegram, setShowTelegram] = useState(false);

  const key = `${year}-${month}-${attempt}`;
  // Boshqa oyga o'tilganda eski oy ma'lumoti ko'rinib qolmasin
  const data = loaded && loaded.year === year && loaded.month === month ? loaded : null;
  const error = failed?.key === key ? failed.message : null;
  const filtered = dept !== "" || position !== "" || status !== "";

  useEffect(() => {
    let stale = false;
    apiFetch<Submissions>(`/reports/submissions?year=${year}&month=${month}`)
      .then(d => { if (!stale) setLoaded(d); })
      .catch(e => { if (!stale) setFailed({ key, message: e instanceof Error ? e.message : "Xatolik" }); });
    return () => { stale = true; };
  }, [year, month, key]);

  function chMonth(dir: number) {
    let m = month + dir; let y = year;
    if (m < 1) { m = 12; y--; } if (m > 12) { m = 1; y++; }
    setYear(y); setMonth(m); setOpenRow(null);
  }

  function clearFilters() { setDept(""); setPosition(""); setStatus(""); }

  // Filtr ro'yxatlari oxirgi yuklangan ma'lumotdan — oy almashayotganda tanlov yo'qolmaydi
  const deptOptions = (loaded?.departments ?? []).map(d => ({ value: String(d.id), label: d.name }));
  const positionOptions = useMemo(() =>
    [...new Set((loaded?.departments ?? []).flatMap(d => d.employees.map(e => e.position)))]
      .sort((a, b) => a.localeCompare(b))
      .map(p => ({ value: p, label: p })), [loaded]);
  const statusOptions = [
    { value: "topshirgan", label: `Topshirgan${data ? ` (${data.submitted})` : ""}` },
    { value: "topshirmagan", label: `Topshirmagan${data ? ` (${data.missing})` : ""}` },
  ];

  const groups = useMemo(() => (data?.departments ?? [])
    .filter(d => !dept || String(d.id) === dept)
    .map(d => ({
      ...d,
      shown: d.employees.filter(e => (!position || e.position === position) && (!status || e.status === status)),
    }))
    .filter(d => d.shown.length > 0), [data, dept, position, status]);

  return (
    <div>
      <Header title="Oylik hisobot" subtitle="Bo'limlar bo'yicha xodimlarning qilgan ish hisobotini ko'ring" />

      <div className="flex items-start justify-between gap-x-4 flex-wrap">
        {topSlot}
        <div className="flex items-center gap-3 mb-5 ml-auto flex-wrap">
          <button onClick={() => setShowTelegram(true)} disabled={!data || data.is_future || data.missing === 0}
            className="flex items-center gap-2 px-4 py-3 text-sm font-bold text-white hover:opacity-90 transition-opacity disabled:opacity-50"
            style={{ background: "#2481CC", borderRadius: 14 }}>
            <Send size={16} /> Topshirmaganlarni guruhga yuborish
          </button>
          <button onClick={() => setShowTable(true)}
            className="flex items-center gap-2 px-4 py-3 text-sm font-bold text-white hover:opacity-90 transition-opacity"
            style={{ background: "#00A86B", borderRadius: 14 }}>
            <FileSpreadsheet size={16} /> XLSX ko&apos;rish
          </button>
        </div>
      </div>

      <div className="px-5 py-4 mb-5" style={CARD}>
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <FilterSelect label="Bo'lim" icon={Building2} value={dept} onChange={setDept} options={deptOptions} />
          <FilterSelect label="Lavozim" icon={BriefcaseBusiness} value={position} onChange={setPosition} options={positionOptions} />
          <FilterSelect label="Qilgan ish hisoboti" icon={ClipboardCheck} value={status} onChange={setStatus} options={statusOptions} />
          <div>
            <span className="block text-xs font-bold mb-1.5" style={{ color: "#3D4557" }}>Davr</span>
            <div className="flex items-center px-1.5" style={FIELD}>
              <CalendarCheck2 size={18} className="ml-1.5 flex-shrink-0" style={{ color: "#5B6475" }} />
              <button onClick={() => chMonth(-1)} aria-label="Oldingi oy" className="w-8 h-8 ml-1 flex items-center justify-center rounded-lg hover:bg-[#F0F6FF]">
                <ChevronLeft size={18} style={{ color: "#1F66E5" }} />
              </button>
              <span className="flex-1 text-center font-bold text-sm whitespace-nowrap" style={{ color: "#0A1629" }}>
                {MON_NAMES[month - 1]} {year}
              </span>
              <button onClick={() => chMonth(1)} aria-label="Keyingi oy" className="w-8 h-8 flex items-center justify-center rounded-lg hover:bg-[#F0F6FF]">
                <ChevronRight size={18} style={{ color: "#1F66E5" }} />
              </button>
            </div>
          </div>
        </div>
        {filtered && (
          <button onClick={clearFilters} className="flex items-center gap-2 mt-3 text-sm font-bold hover:opacity-70" style={{ color: "#1F66E5" }}>
            <RotateCcw size={15} /> Filtrlarni tozalash
          </button>
        )}
      </div>

      {error ? (
        <div className="py-16 text-center" style={CARD}>
          <p role="alert" className="font-bold text-sm" style={{ color: "#D93636" }}>{error}</p>
          <button onClick={() => setAttempt(a => a + 1)} className="mt-4 px-5 py-2.5 text-sm font-bold text-white"
            style={{ background: "#3F8CFF", borderRadius: 10 }}>Qayta urinish</button>
        </div>
      ) : !data ? (
        <div className="flex items-center justify-center py-20">
          <Loader2 size={28} className="animate-spin" style={{ color: "#3F8CFF" }} />
        </div>
      ) : groups.length === 0 ? (
        <div className="py-16 text-center" style={CARD}>
          <Users size={36} style={{ color: "#C4CBD6", margin: "0 auto" }} />
          <p className="font-bold text-sm mt-3" style={{ color: "#0A1629" }}>
            {filtered ? "Tanlangan filtrlar bo'yicha xodim yo'q" : "Xodimlar topilmadi"}
          </p>
        </div>
      ) : (
        <div className="flex flex-col gap-5">
          {groups.map(g => (
            <section key={g.id} className="p-3 md:p-4" style={CARD}>
              <div className="flex items-center justify-between gap-3 mb-3 flex-wrap">
                <div className="flex items-center gap-3 min-w-0">
                  <span className="w-12 h-12 flex items-center justify-center flex-shrink-0" style={{ background: "#DCE8FF", borderRadius: 14 }}>
                    <Building2 size={22} style={{ color: "#1F66E5" }} />
                  </span>
                  <h2 className="text-lg font-bold" style={{ color: "#0A1629", lineHeight: 1.25 }}>{g.name}</h2>
                  <span className="px-3 py-1.5 text-xs font-bold whitespace-nowrap" style={{ background: "#E5EDFF", color: "#24407A", borderRadius: 14 }}>
                    {g.employees.length} ta xodim
                  </span>
                </div>
                {!data.is_future && (
                  <div className="flex items-center gap-2 flex-wrap">
                    <StatPill icon={CheckCircle2} label="Topshirgan" color="#008A64" bg="#EAF8F2"
                      value={g.employees.filter(e => e.status === "topshirgan").length} />
                    <StatPill icon={XCircle} label="Topshirmagan" color="#D93636" bg="#FFF0F0"
                      value={g.employees.filter(e => e.status === "topshirmagan").length} />
                  </div>
                )}
              </div>

              <div className={`hidden px-5 py-3 text-sm font-bold ${ROW_GRID}`}
                style={{ color: "#24304A", background: "#E3EAF5", borderRadius: 8 }}>
                <span>#</span>
                <span>F.I.Sh.</span>
                <span>Lavozimi</span>
                <span>Qilgan ish hisoboti ({data.period_label})</span>
                <span>Hisobot</span>
              </div>
              {g.shown.map((e, i) => (
                <SubmissionRow key={e.employee_id} emp={e} index={i + 1} year={year} month={month} isFuture={data.is_future}
                  open={openRow === e.employee_id}
                  onToggle={() => setOpenRow(openRow === e.employee_id ? null : e.employee_id)}
                  onFullReport={() => setReportTarget(e.employee_id)} />
              ))}
            </section>
          ))}
        </div>
      )}

      {reportTarget !== null && (
        <MonthlyReportModal employeeId={reportTarget} year={year} month={month} onClose={() => setReportTarget(null)} />
      )}
      {showTable && <MonthlyTableModal year={year} month={month} onClose={() => setShowTable(false)} />}
      {showTelegram && <TelegramMissingModal year={year} month={month} onClose={() => setShowTelegram(false)} />}
    </div>
  );
}
