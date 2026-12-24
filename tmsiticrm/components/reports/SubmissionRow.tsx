"use client";

import { useState } from "react";
import { Eye, FileText, Loader2, CheckCircle2, XCircle } from "lucide-react";
import { apiFetch } from "@/lib/api";

export interface SubmissionFile { id: number; file_name: string; uploaded_at: string | null; }
export interface SubmissionPeriod {
  week: number; label: string; submitted: boolean;
  report_id: number | null; uploaded_at: string | null; ball: number | null;
  excerpt: string | null; files: SubmissionFile[];
}
export type SubmissionStatus = "topshirgan" | "topshirmagan";
export interface SubmissionEmployee {
  employee_id: number; full_name: string; position: string;
  status: SubmissionStatus; periods: SubmissionPeriod[];
}

/** Ustunlar: # | F.I.Sh. | lavozim | qilgan ish hisoboti | hisobot ko'rish */
export const ROW_GRID = "md:grid md:grid-cols-[24px_minmax(0,1.2fr)_minmax(0,0.9fr)_minmax(0,1.6fr)_140px] md:items-center md:gap-5";

const AVATAR_COLORS = ["#3F8CFF", "#6D5DD3", "#00A578", "#C98A00", "#E04F4F", "#0E9DBD", "#E0722A"];

function initials(n: string) {
  return n.split(" ").filter(Boolean).map(w => w[0]).join("").toUpperCase().slice(0, 2);
}

function FileButton({ reportId, file }: { reportId: number; file: SubmissionFile }) {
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
      className="inline-flex items-center gap-2 text-xs font-bold hover:bg-[#E3EEFF] transition-colors px-2.5 py-1.5 max-w-[190px]"
      style={{ background: "#F0F6FF", color: state === "error" ? "#D93636" : "#1F5FBF", borderRadius: 9 }}>
      <FileText size={14} className="flex-shrink-0" />
      <span className="truncate">{file.file_name}</span>
      {state === "loading" && <Loader2 size={13} className="animate-spin flex-shrink-0" />}
    </button>
  );
}

function Status({ emp, isFuture }: { emp: SubmissionEmployee; isFuture: boolean }) {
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

export default function SubmissionRow({ emp, index, isFuture, onOpen }: {
  emp: SubmissionEmployee; index: number; isFuture: boolean; onOpen: () => void;
}) {
  const color = AVATAR_COLORS[emp.employee_id % AVATAR_COLORS.length];
  return (
    <div style={{ borderTop: index > 1 ? "1px solid #DFE7F2" : undefined }}>
      <div onClick={onOpen} className={`px-3 md:px-5 py-3 cursor-pointer hover:bg-[#F8FBFF] transition-colors ${ROW_GRID}`}>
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
        <button onClick={e => { e.stopPropagation(); onOpen(); }}
          aria-label={`${emp.full_name}: hisobotni ko'rish`}
          className="mt-3 md:mt-0 w-full md:w-auto inline-flex items-center justify-center gap-2 px-3 py-2 text-xs font-bold whitespace-nowrap hover:bg-[#D3E4FF] transition-colors"
          style={{ background: "#E5EFFF", color: "#1F66E5", borderRadius: 14 }}>
          <Eye size={15} /> Hisobot ko&apos;rish
        </button>
      </div>
    </div>
  );
}
