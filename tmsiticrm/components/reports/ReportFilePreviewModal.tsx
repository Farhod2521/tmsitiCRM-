"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Download, FileText, Loader2, X } from "lucide-react";
import { apiFetch } from "@/lib/api";

export interface ReportFileRef { reportId: number; fileId: number; fileName: string; }
interface Sheet { name: string; rows: string[][]; truncated: boolean; }
type Content =
  | { kind: "docx" | "other" }
  | { kind: "pdf" | "image"; url: string }
  | { kind: "xlsx"; sheets: Sheet[] };

const IMAGE_TYPES: Record<string, string> = { png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", webp: "image/webp", gif: "image/gif" };

function toBytes(dataUri: string) {
  const bin = atob(dataUri.slice(dataUri.indexOf(",") + 1));
  return Uint8Array.from(bin, ch => ch.charCodeAt(0));
}

function SheetTable({ sheets }: { sheets: Sheet[] }) {
  const [tab, setTab] = useState(0);
  const sheet = sheets[tab];
  return (
    <div className="p-3 sm:p-5">
      {sheets.length > 1 && (
        <div className="flex gap-1.5 mb-3 flex-wrap">
          {sheets.map((s, i) => (
            <button key={i} onClick={() => setTab(i)} aria-pressed={i === tab} className="px-3 py-1.5 text-xs font-bold"
              style={{ background: i === tab ? "#00A86B" : "#FFFFFF", color: i === tab ? "#FFFFFF" : "#3D4557", borderRadius: 9 }}>{s.name}</button>
          ))}
        </div>
      )}
      {!sheet || sheet.rows.length === 0 ? (
        <p className="text-sm py-10 text-center" style={{ color: "#5B6475" }}>Bu varaq bo&apos;sh</p>
      ) : (
        <table className="text-sm" style={{ borderCollapse: "collapse", background: "#FFFFFF", color: "#24304A" }}>
          <tbody>
            {sheet.rows.map((row, r) => (
              <tr key={r}>
                <td className="px-2 py-1.5 text-xs text-center" style={{ border: "1px solid #DFE7F2", background: "#F0F4FA", color: "#5B6475" }}>{r + 1}</td>
                {row.map((v, c) => (
                  <td key={c} className="px-2.5 py-1.5 align-top whitespace-pre-line" style={{ border: "1px solid #DFE7F2", minWidth: 60, maxWidth: 420 }}>{v}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {sheet?.truncated && (
        <p className="text-xs mt-3" style={{ color: "#5B6475" }}>Jadvalning bir qismi ko&apos;rsatildi. To&apos;liq ko&apos;rish uchun yuklab oling.</p>
      )}
    </div>
  );
}

/** Hisobotga biriktirilgan faylni (Word, PDF, Excel, rasm) saytning o'zida ko'rsatadi. */
export default function ReportFilePreviewModal({ file, onClose }: { file: ReportFileRef; onClose: () => void }) {
  const { reportId, fileId, fileName } = file;
  const [data, setData] = useState<string | null>(null);
  const [content, setContent] = useState<Content | null>(null);
  const [error, setError] = useState<string | null>(null);
  const docx = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let stale = false;
    let url: string | null = null;
    (async () => {
      const base = `/reports/weekly/${reportId}/files/${fileId}`;
      const d = await apiFetch<{ file_name: string; file_b64: string }>(`${base}/download`);
      if (stale) return;
      setData(d.file_b64);
      const ext = fileName.split(".").pop()?.toLowerCase() ?? "";
      if (ext === "docx") {
        const { renderAsync } = await import("docx-preview");
        if (stale || !docx.current) return;
        await renderAsync(new Blob([toBytes(d.file_b64)]), docx.current, undefined, { className: "docx-render", inWrapper: true });
        if (stale) return;
        // Hujjatdagi havolalar: faqat xavfsizlari, yangi oynada
        docx.current.querySelectorAll("a[href]").forEach(a => {
          const href = a.getAttribute("href") ?? "";
          if (/^(https?:|mailto:)/i.test(href)) { a.setAttribute("target", "_blank"); a.setAttribute("rel", "noopener noreferrer"); }
          else if (!href.startsWith("#")) a.removeAttribute("href");
        });
        setContent({ kind: "docx" });
      } else if (ext === "xlsx") {
        const sheets = await apiFetch<Sheet[]>(`${base}/table`);
        if (!stale) setContent({ kind: "xlsx", sheets });
      } else if (ext === "pdf" || IMAGE_TYPES[ext]) {
        url = URL.createObjectURL(new Blob([toBytes(d.file_b64)], { type: IMAGE_TYPES[ext] ?? "application/pdf" }));
        setContent({ kind: ext === "pdf" ? "pdf" : "image", url });
      } else {
        setContent({ kind: "other" });
      }
    })().catch(e => { if (!stale) setError(e instanceof Error ? e.message : "Xatolik"); });
    return () => { stale = true; if (url) URL.revokeObjectURL(url); };
  }, [reportId, fileId, fileName]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  function download() {
    if (!data) return;
    const a = document.createElement("a");
    a.href = data;
    a.download = fileName;
    a.click();
  }

  const unsupported = content?.kind === "other";

  // body ga chiqariladi: backdrop-filter'li va surilgan modal ichida "fixed" siljib qoladi
  return createPortal(
    <div className="fixed inset-0 z-[70] flex items-center justify-center p-2 sm:p-4 cursor-default" style={{ background: "rgba(10,22,41,0.6)" }}
      onClick={e => { e.stopPropagation(); onClose(); }}>
      <div role="dialog" aria-modal="true" aria-label={fileName} className="w-full max-w-5xl h-[95vh] flex flex-col overflow-hidden"
        style={{ background: "#FFFFFF", borderRadius: 20, boxShadow: "0 20px 60px rgba(10,22,41,0.3)" }}
        onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between gap-3 px-4 sm:px-5 py-3.5 flex-shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="w-9 h-9 flex items-center justify-center flex-shrink-0" style={{ background: "#E5EFFF", borderRadius: 10 }}>
              <FileText size={17} style={{ color: "#1F66E5" }} />
            </span>
            <p className="font-bold text-sm truncate" style={{ color: "#0A1629" }}>{fileName}</p>
          </div>
          <div className="flex items-center gap-2 flex-shrink-0">
            <button onClick={download} disabled={!data} aria-label="Yuklab olish"
              className="flex items-center gap-1.5 px-3 h-9 text-xs font-bold hover:opacity-80 transition-opacity disabled:opacity-50"
              style={{ background: "#EAF8F2", borderRadius: 10, color: "#008A64" }}>
              <Download size={14} /> <span className="hidden sm:inline">Yuklab olish</span>
            </button>
            <button onClick={onClose} aria-label="Yopish" className="w-9 h-9 flex items-center justify-center hover:opacity-70" style={{ background: "#F4F9FD", borderRadius: 10 }}>
              <X size={16} style={{ color: "#5B6475" }} />
            </button>
          </div>
        </div>

        <div className="flex-1 min-h-0 overflow-auto" style={{ background: "#E9EFF7" }}>
          {error || unsupported ? (
            <div className="flex flex-col items-center justify-center h-full text-center px-6">
              <FileText size={36} style={{ color: "#A9B6C8" }} />
              <p className="font-bold mt-3 text-sm" style={{ color: "#0A1629" }}>
                {unsupported ? "Bu turdagi faylni saytda ko'rsatib bo'lmaydi" : "Faylni ochib bo'lmadi"}
              </p>
              <p className="text-sm mt-1" style={{ color: "#5B6475" }}>{unsupported ? "Ko'rish uchun yuklab oling" : error}</p>
            </div>
          ) : !content && (
            <div className="flex items-center justify-center h-full"><Loader2 size={28} className="animate-spin" style={{ color: "#3F8CFF" }} /></div>
          )}
          {!error && content?.kind === "pdf" && <iframe src={content.url} title={fileName} className="w-full h-full block" style={{ border: "none" }} />}
          {!error && content?.kind === "image" && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={content.url} alt={fileName} className="max-w-full mx-auto block p-3" />
          )}
          {!error && content?.kind === "xlsx" && <SheetTable sheets={content.sheets} />}
          <div ref={docx} hidden={!!error || content?.kind !== "docx"} />
        </div>
      </div>
    </div>,
    document.body,
  );
}
