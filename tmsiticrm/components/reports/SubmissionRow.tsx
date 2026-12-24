"use client";

import { useState, useEffect } from "react";
import { Download, Eye, EyeOff, FileText, Loader2, CheckCircle2, XCircle, MinusCircle, ClipboardList } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { fmtDateTimeUz } from "@/lib/datetime";

export interface SubmissionFile { id: number; file_name: string; uploaded_at: string | null; }
export interface SubmissionPeriod {
  week: number; label: string; submitted: boolean;
  report_id: number | null; uploaded_at: string | null; ball: number | null;
  excerpt: string | null; description: string | null; files: SubmissionFile[];
}
export type SubmissionStatus = "topshirgan" | "topshirmagan" | "talab_etilmaydi";
export interface SubmissionEmployee {
  employee_id: number; full_name: string; position: string;
  status: SubmissionStatus; exempt_reason: string | null; periods: SubmissionPeriod[];
}

/** Ustunlar: # | F.I.Sh. | lavozim | qilgan ish hisoboti | hisobot ko'rish */
export const ROW_GRID = "md:grid md:grid-cols-[24px_minmax(0,1.2fr)_minmax(0,0.9fr)_minmax(0,1.6fr)_140px] md:items-center md:gap-5";

const AVATAR_COLORS = ["#3F8CFF", "#6D5DD3", "#00A578", "#C98A00", "#E04F4F", "#0E9DBD", "#E0722A"];

function initials(n: string) {
  return n.split(" ").filter(Boolean).map(w => w[0]).join("").toUpperCase().slice(0, 2);
}

function FileButton({ reportId, file, full }: { reportId: number; file: SubmissionFile; full?: boolean }) {
  const [state, setState] = useState<"idle" | "loading" | "error">("idle");

  async function download() {
    setState("loading");
    try {
      const d = await apiFetch<{ file_name: string; file_b64: string }>(`/reports/weekly/${reportId}/files/${file.id}/download`);
      const a = document.createElement("a");
      a.href = d.file_b64;
      a.download = d.file_name || file.file_name;
      a.click();
      setState("idle");
    } catch {
      setState("error");
    }
  }

  return (
    <button onClick={e => { e.stopPropagation(); download(); }} disabled={state === "loading"}
      title={state === "error" ? "Yuklab bo'lmadi, qayta bosing" : `${file.file_name} — yuklab olish`}
      className={`inline-flex items-center gap-2 text-xs font-bold hover:bg-[#E3EEFF] transition-colors ${full ? "w-full px-3 py-2.5" : "px-2.5 py-1.5 max-w-[190px]"}`}
      style={{ background: "#F0F6FF", color: state === "error" ? "#D93636" : "#1F5FBF", borderRadius: 9 }}>
      <FileText size={14} className="flex-shrink-0" />
      <span className={`truncate ${full ? "flex-1 text-left" : ""}`}>{file.file_name}</span>
      {state === "loading" ? <Loader2 size={13} className="animate-spin flex-shrink-0" />
        : full && <Download size={14} className="flex-shrink-0" />}
    </button>
  );
}

/** Topshirilgan hisobot: to'liq ish tavsifi va fayllar. */
function Detail({ emp, year, month, onFullReport }: {
  emp: SubmissionEmployee; year: number; month: number; onFullReport: () => void;
}) {
  const [periods, setPeriods] = useState<SubmissionPeriod[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const hasReport = emp.status === "topshirgan";

  useEffect(() => {
    if (!hasReport) return;
    let stale = false;
    apiFetch<SubmissionPeriod[]>(`/reports/submissions/${emp.employee_id}?year=${year}&month=${month}`)
      .then(p => { if (!stale) setPeriods(p); })
      .catch(e => { if (!stale) setError(e instanceof Error ? e.message : "Xatolik"); });
    return () => { stale = true; };
  }, [hasReport, emp.employee_id, year, month]);

  return (
    <div className="px-3 md:pl-16 md:pr-5 pb-5 pt-2">
      {error ? (
        <p role="alert" className="text-sm font-bold" style={{ color: "#D93636" }}>{error}</p>
      ) : hasReport && !periods ? (
        <Loader2 size={20} className="animate-spin my-3" style={{ color: "#3F8CFF" }} />
      ) : hasReport ? (
        <div className="flex flex-col gap-4">
          {periods!.map(p => (
            <div key={p.week}>
              {periods!.length > 1 && (
                <p className="text-sm font-bold mb-2" style={{ color: "#0A1629" }}>{p.week}-hafta ({p.label})</p>
              )}
              {!p.submitted ? (
                <p className="text-sm font-bold" style={{ color: "#D93636" }}>Hisobot topshirmagan</p>
              ) : (
                <div className="grid gap-5 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
                  <div>
                    <p className="text-xs font-bold mb-1.5" style={{ color: "#7D8592" }}>Qilgan ishi</p>
                    {p.description ? (
                      <div className="text-sm rte-content overflow-x-auto" style={{ color: "#3D4557", lineHeight: 1.7 }}
                        dangerouslySetInnerHTML={{ __html: p.description }} />
                    ) : (
                      <p className="text-sm" style={{ color: "#7D8592" }}>Tavsif yozilmagan, faqat fayl yuklangan</p>
                    )}
                  </div>
                  <div>
                    <p className="text-xs font-bold mb-1.5" style={{ color: "#7D8592" }}>
                      Fayllar{p.files.length > 0 && ` (${p.files.length})`}
                    </p>
                    {p.files.length > 0 ? (
                      <div className="flex flex-col gap-1.5">
                        {p.files.map(f => <FileButton key={f.id} reportId={p.report_id!} file={f} full />)}
                      </div>
                    ) : (
                      <p className="text-sm" style={{ color: "#7D8592" }}>Fayl yuklanmagan</p>
                    )}
                    <p className="text-xs mt-3" style={{ color: "#7D8592" }}>
                      {p.uploaded_at && `Yuklangan: ${fmtDateTimeUz(p.uploaded_at, true)}`}
                      {p.ball != null && <b style={{ color: "#008A64" }}>{p.uploaded_at && " · "}Ball: {p.ball}</b>}
                    </p>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      ) : (
        <p className="text-sm" style={{ color: "#7D8592" }}>
          {emp.status === "topshirmagan"
            ? "Bu oy uchun ish tavsifi ham, fayl ham yuklanmagan."
            : `Hisobot talab etilmaydi: ${emp.exempt_reason}.`}
        </p>
      )}
      <button onClick={onFullReport}
        className="inline-flex items-center gap-2 mt-4 px-3.5 py-2 text-xs font-bold text-white hover:opacity-90 transition-opacity"
        style={{ background: "#3F8CFF", borderRadius: 9 }}>
        <ClipboardList size={14} /> To&apos;liq oylik hisobot (davomat, ballar)
      </button>
    </div>
  );
}

function Status({ emp, isFuture }: { emp: SubmissionEmployee; isFuture: boolean }) {
  if (emp.status === "talab_etilmaydi") {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-bold" style={{ color: "#7D8592" }}>
        <MinusCircle size={15} /> {emp.exempt_reason}
      </span>
    );
  }
  if (emp.status === "topshirmagan") {
    if (isFuture) return <span className="text-xs font-bold" style={{ color: "#7D8592" }}>Oy hali boshlanmagan</span>;
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-bold"
        style={{ background: "#FFECEC", color: "#D93636", borderRadius: 9 }}>
        <XCircle size={15} /> Hisobot topshirmagan
      </span>
    );
  }
  const done = emp.periods.filter(p => p.submitted);
  const files = done.flatMap(p => p.files.map(f => ({ f, reportId: p.report_id! })));
  const excerpt = done.find(p => p.excerpt)?.excerpt;
  return (
    <div className="min-w-0">
      <p className="flex items-center gap-1.5 text-xs font-bold min-w-0" style={{ color: "#008A64" }}>
        <CheckCircle2 size={15} className="flex-shrink-0" />
        <span className="flex-shrink-0">
          Topshirgan{emp.periods.length > 1 && ` ${done.length}/${emp.periods.length} hafta`}
        </span>
        {excerpt && <span className="truncate font-normal" style={{ color: "#5B6475" }}>{excerpt}</span>}
      </p>
      {files.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 mt-1.5">
          {files.slice(0, 2).map(({ f, reportId }) => <FileButton key={`${reportId}-${f.id}`} reportId={reportId} file={f} />)}
          {files.length > 2 && (
            <span className="text-xs font-bold" style={{ color: "#5B6475" }}>yana {files.length - 2} ta</span>
          )}
        </div>
      )}
    </div>
  );
}

export default function SubmissionRow({ emp, index, year, month, isFuture, open, onToggle, onFullReport }: {
  emp: SubmissionEmployee; index: number; year: number; month: number; isFuture: boolean;
  open: boolean; onToggle: () => void; onFullReport: () => void;
}) {
  const color = AVATAR_COLORS[emp.employee_id % AVATAR_COLORS.length];
  return (
    <div style={{ borderTop: index > 1 ? "1px solid #DFE7F2" : undefined, background: open ? "#F8FBFF" : undefined }}>
      <div onClick={onToggle} className={`px-3 md:px-5 py-3 cursor-pointer hover:bg-[#F8FBFF] transition-colors ${ROW_GRID}`}>
        <span className="hidden md:block text-sm font-bold" style={{ color: "#0A1629" }}>{index}</span>
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-10 h-9 flex items-center justify-center text-xs font-bold flex-shrink-0"
            style={{ background: `${color}22`, color, borderRadius: 12 }}>
            {initials(emp.full_name)}
          </div>
          <div className="min-w-0">
            <p className="text-sm font-bold" style={{ color: "#0A1629" }}>{emp.full_name}</p>
            <p className="text-xs mt-0.5 md:hidden" style={{ color: "#5B6475" }}>{emp.position}</p>
          </div>
        </div>
        <p className="hidden md:block text-sm" style={{ color: "#3D4557" }}>{emp.position}</p>
        <div className="mt-2.5 md:mt-0 min-w-0"><Status emp={emp} isFuture={isFuture} /></div>
        <button onClick={e => { e.stopPropagation(); onToggle(); }} aria-expanded={open}
          aria-label={`${emp.full_name}: ${open ? "hisobotni yopish" : "hisobotni ko'rish"}`}
          className="mt-3 md:mt-0 w-full md:w-auto inline-flex items-center justify-center gap-2 px-3 py-2 text-xs font-bold whitespace-nowrap hover:bg-[#D3E4FF] transition-colors"
          style={{ background: "#E5EFFF", color: "#1F66E5", borderRadius: 14 }}>
          {open ? <EyeOff size={15} /> : <Eye size={15} />} {open ? "Yopish" : "Hisobot ko'rish"}
        </button>
      </div>
      {open && <Detail emp={emp} year={year} month={month} onFullReport={onFullReport} />}
    </div>
  );
}
