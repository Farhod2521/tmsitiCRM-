"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Header from "@/components/layout/Header";
import NoteFileLink from "@/components/attendance/NoteFileLink";
import NoteProofInfo from "@/components/attendance/NoteProofInfo";
import { apiFetch } from "@/lib/api";
import { fmtDateTimeUz } from "@/lib/datetime";
import {
  AlarmClock, UserX, MapPinned, DoorOpen, Loader2, CheckCircle2, XCircle, Hourglass, Circle, Inbox, Send,
  Upload, X as XIcon, FileQuestion, Paperclip,
} from "lucide-react";

type NoteType = "kechikish" | "kelmaslik" | "obyektda" | "ruxsat";
type ReviewStatus = "bolim_kutilmoqda" | "kutilmoqda" | "kadr_tasdiqladi" | "hujjat_kutilmoqda" | "sababli" | "sababsiz";

interface MyNote {
  id: number;
  note_type: NoteType;
  text: string | null;
  date_from: string;
  date_to: string;
  expected_time: string | null;
  object_time_from: string | null;
  object_time_to: string | null;
  file_name?: string | null;
  created_at: string;
  review_status: ReviewStatus;
  bolim_by_nomi: string | null;
  bolim_at: string | null;
  reviewed_by_nomi: string | null;
  reviewed_at: string | null;
  zamdirektor_by_nomi: string | null;
  zamdirektor_at: string | null;
  pending_stage: string | null;
  pending_with: string | null;
  review_comment?: string | null;
  doc_request_comment?: string | null;
  doc_requested_by_nomi?: string | null;
  doc_requested_at?: string | null;
  proof_file_name?: string | null;
  proof_text?: string | null;
  proof_at?: string | null;
}

const TYPE_CFG: Record<NoteType, { label: string; icon: typeof AlarmClock; color: string; bg: string }> = {
  obyektda:  { label: "Obyektda",       icon: MapPinned,  color: "#3F8CFF", bg: "rgba(63,140,255,0.12)" },
  kechikish: { label: "Kechikaman",     icon: AlarmClock, color: "#E0A400", bg: "rgba(224,164,0,0.15)" },
  kelmaslik: { label: "Kelmayman",      icon: UserX,      color: "#FF5C5C", bg: "rgba(255,92,92,0.12)" },
  ruxsat:    { label: "Ruxsat so'rash", icon: DoorOpen,   color: "#6D5DD3", bg: "rgba(109,93,211,0.12)" },
};

const STATUS_CFG: Record<ReviewStatus, { label: string; color: string; bg: string }> = {
  bolim_kutilmoqda: { label: "Bo'lim boshlig'ida", color: "#B4780C", bg: "rgba(255,189,33,0.15)" },
  kutilmoqda:       { label: "Kadrlar bo'limida",  color: "#FF8C42", bg: "rgba(255,140,66,0.13)" },
  kadr_tasdiqladi:  { label: "Zamdirektorda",      color: "#3F8CFF", bg: "rgba(63,140,255,0.12)" },
  hujjat_kutilmoqda: { label: "Hujjat so'raldi",   color: "#D46A1F", bg: "rgba(255,140,66,0.13)" },
  sababli:          { label: "Tasdiqlandi",        color: "#00A578", bg: "rgba(0,165,120,0.12)" },
  sababsiz:         { label: "Rad etildi",         color: "#FF5C5C", bg: "rgba(255,92,92,0.12)" },
};

type Filter = "barchasi" | "jarayonda" | "sababli" | "sababsiz";
const PENDING: ReviewStatus[] = ["bolim_kutilmoqda", "kutilmoqda", "kadr_tasdiqladi", "hujjat_kutilmoqda"];
const DOC_WAIT: ReviewStatus = "hujjat_kutilmoqda";
const PROOF_EXT = ".pdf,.jpg,.jpeg,.png,.heic,.webp,.doc,.docx,.xls,.xlsx,.txt";
const MAX_FILE = 5 * 1024 * 1024;

function fmtDay(s: string) {
  const [y, m, d] = s.split("-");
  return `${d}.${m}.${y}`;
}

type StepState = "done" | "rejected" | "waiting" | "next";
interface Step { title: string; state: StepState; who?: string | null; at?: string | null }

/** Bosqichlar: bo'lim boshlig'i (bo'lsa) → kadr — backend'dagi note_flow._progress bilan bir xil. */
function stepsOf(n: MyNote): Step[] {
  const hasBolim = !!n.bolim_by_nomi || n.review_status === "bolim_kutilmoqda";
  const raw: { stage: ReviewStatus; title: string; who: string | null; at: string | null }[] = [
    ...(hasBolim ? [{ stage: "bolim_kutilmoqda" as ReviewStatus, title: "Bo'lim boshlig'i", who: n.bolim_by_nomi, at: n.bolim_at }] : []),
    { stage: "kutilmoqda", title: "Kadrlar bo'limi", who: n.reviewed_by_nomi, at: n.reviewed_at },
    // Zamdirektor bosqichi olib tashlangan — faqat eski, zamdirektorga borgan arizalarda ko'rinadi
    ...(n.zamdirektor_by_nomi || n.review_status === "kadr_tasdiqladi"
      ? [{ stage: "kadr_tasdiqladi" as ReviewStatus, title: "Zamdirektor", who: n.zamdirektor_by_nomi, at: n.zamdirektor_at }] : []),
  ];
  const rejected = n.review_status === "sababsiz";
  let stopped = false;
  return raw.map((s, i) => {
    if (stopped) return { title: s.title, state: "next" };
    if (s.who) {
      const lastDecider = i === raw.length - 1 || !raw[i + 1].who;
      if (rejected && lastDecider) { stopped = true; return { title: s.title, state: "rejected", who: s.who, at: s.at }; }
      return { title: s.title, state: "done", who: s.who, at: s.at };
    }
    if (n.review_status === s.stage) {
      stopped = true;
      return { title: s.title, state: "waiting", who: n.pending_with };
    }
    if (n.review_status === DOC_WAIT && s.stage === "kutilmoqda") {
      stopped = true;
      return { title: s.title, state: "waiting", who: "sizdan asos hujjat kutilmoqda" };
    }
    return { title: s.title, state: "next" };
  });
}

const STEP_ICON: Record<StepState, { icon: typeof Circle; color: string }> = {
  done:     { icon: CheckCircle2, color: "#00A578" },
  rejected: { icon: XCircle,      color: "#FF5C5C" },
  waiting:  { icon: Hourglass,    color: "#E0A400" },
  next:     { icon: Circle,       color: "#C9D2E0" },
};

function Steps({ n }: { n: MyNote }) {
  return (
    <div className="flex flex-col gap-1.5">
      {stepsOf(n).map((s, i) => {
        const { icon: Icon, color } = STEP_ICON[s.state];
        return (
          <div key={i} className="flex items-start gap-1.5 text-xs leading-snug">
            <Icon size={14} className="flex-shrink-0 mt-px" style={{ color }} />
            <span style={{ color: s.state === "next" ? "#A8B0BD" : "#3D4557" }}>
              <b style={{ color: s.state === "next" ? "#A8B0BD" : "#0A1629" }}>{s.title}</b>
              {s.state === "waiting" && <> — <span style={{ color: "#B4780C" }}>kutilmoqda{s.who ? ` (${s.who})` : ""}</span></>}
              {(s.state === "done" || s.state === "rejected") && (
                <> — {s.who}{s.state === "rejected" ? " rad etdi" : ""}{s.at ? <span style={{ color: "#91929E" }}> · {fmtDateTimeUz(s.at)}</span> : null}</>
              )}
            </span>
          </div>
        );
      })}
    </div>
  );
}

function NowWith({ n, onUpload }: { n: MyNote; onUpload: (n: MyNote) => void }) {
  const st = STATUS_CFG[n.review_status] ?? STATUS_CFG.kutilmoqda;
  return (
    <div>
      <span className="inline-block px-2.5 py-1 text-xs font-bold whitespace-nowrap" style={{ background: st.bg, color: st.color, borderRadius: 8 }}>
        {st.label}
      </span>
      {PENDING.includes(n.review_status) && n.pending_with && (
        <p className="text-xs mt-1.5 font-semibold" style={{ color: "#0A1629" }}>{n.pending_with}</p>
      )}
      {n.review_status === DOC_WAIT && (
        <button onClick={() => onUpload(n)}
          className="mt-2 flex items-center gap-1.5 px-3 py-2 text-xs font-bold text-white whitespace-nowrap hover:opacity-90"
          style={{ background: "#FF8C42", borderRadius: 10 }}>
          <Upload size={13} /> Hujjat yuklash
        </button>
      )}
    </div>
  );
}

function readAsDataUrl(f: File): Promise<string> {
  return new Promise((res, rej) => {
    const r = new FileReader();
    r.onload = () => res(String(r.result));
    r.onerror = () => rej(new Error("Faylni o'qib bo'lmadi"));
    r.readAsDataURL(f);
  });
}

/** Kadr so'ragan asos hujjat/rasmni yuklash oynasi. */
function ProofModal({ n, onClose, onDone }: { n: MyNote; onClose: () => void; onDone: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function submit() {
    if (!file) { setErr("Hujjat yoki rasm tanlang"); return; }
    if (file.size > MAX_FILE) { setErr("Fayl hajmi 5 MB dan oshmasligi kerak"); return; }
    setBusy(true); setErr(null);
    try {
      const file_data = await readAsDataUrl(file);
      await apiFetch(`/attendance/notes/${n.id}/proof`, {
        method: "POST", body: JSON.stringify({ file_name: file.name, file_data, text: text.trim() || null }),
      });
      window.dispatchEvent(new Event("crm:mutated"));
      onDone();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Xatolik");
    } finally { setBusy(false); }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: "rgba(10,22,41,0.45)" }}
      onClick={() => !busy && onClose()}>
      <div className="w-full max-w-[500px] p-6 flex flex-col gap-4" style={{ background: "#FFFFFF", borderRadius: 20 }} onClick={e => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="text-lg font-bold" style={{ color: "#0A1629" }}>Asos hujjat yuklash</h3>
            <p className="text-sm" style={{ color: "#7D8592" }}>{TYPE_CFG[n.note_type]?.label} · {dates(n).d}</p>
          </div>
          <button onClick={onClose} disabled={busy} aria-label="Yopish" className="w-8 h-8 flex items-center justify-center rounded-lg hover:bg-[#F4F9FD]">
            <XIcon size={18} style={{ color: "#7D8592" }} />
          </button>
        </div>
        <div className="px-3.5 py-2.5 text-[13px]" style={{ background: "rgba(255,140,66,0.1)", borderRadius: 12 }}>
          <p className="flex items-center gap-1.5 font-bold" style={{ color: "#D46A1F" }}>
            <FileQuestion size={15} /> {n.doc_requested_by_nomi || "Kadrlar bo'limi"} so&apos;radi:
          </p>
          <p className="mt-1" style={{ color: "#3D4557", whiteSpace: "pre-wrap" }}>{n.doc_request_comment || "—"}</p>
        </div>
        <label className="flex flex-col items-center justify-center gap-2 px-4 py-6 cursor-pointer text-center hover:bg-[#F8FAFF]"
          style={{ border: "2px dashed #D0D9E8", borderRadius: 14 }}>
          {file ? <Paperclip size={22} style={{ color: "#3F8CFF" }} /> : <Upload size={22} style={{ color: "#91929E" }} />}
          <span className="text-sm font-bold break-all" style={{ color: file ? "#0A1629" : "#7D8592" }}>
            {file ? file.name : "Hujjat yoki rasmni tanlang"}
          </span>
          <span className="text-xs" style={{ color: "#A8B0BD" }}>Rasm, PDF, Word — 5 MB gacha</span>
          <input type="file" accept={PROOF_EXT} className="hidden" onChange={e => { setFile(e.target.files?.[0] ?? null); setErr(null); }} />
        </label>
        <textarea value={text} onChange={e => setText(e.target.value)} rows={3} placeholder="Izoh (ixtiyoriy)"
          className="w-full px-3.5 py-2.5 text-sm outline-none resize-none focus:border-[#3F8CFF]"
          style={{ border: "1.5px solid #E4EAF2", borderRadius: 12, color: "#0A1629" }} />
        {err && <p className="text-sm font-semibold" style={{ color: "#E5484D" }}>{err}</p>}
        <div className="flex justify-end gap-2">
          <button onClick={onClose} disabled={busy} className="px-4 py-2.5 text-sm font-bold" style={{ background: "#F4F9FD", color: "#3D4557", borderRadius: 12 }}>
            Bekor qilish
          </button>
          <button onClick={submit} disabled={busy}
            className="flex items-center gap-1.5 px-4 py-2.5 text-sm font-bold text-white disabled:opacity-50 hover:opacity-90"
            style={{ background: "#3F8CFF", borderRadius: 12 }}>
            {busy ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />} Qayta yuborish
          </button>
        </div>
      </div>
    </div>
  );
}

function TypeBadge({ t }: { t: NoteType }) {
  const c = TYPE_CFG[t];
  const Icon = c.icon;
  return (
    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-bold whitespace-nowrap" style={{ background: c.bg, color: c.color, borderRadius: 8 }}>
      <Icon size={13} /> {c.label}
    </span>
  );
}

function dates(n: MyNote) {
  const d = n.date_from === n.date_to ? fmtDay(n.date_from) : `${fmtDay(n.date_from)} — ${fmtDay(n.date_to)}`;
  const extra = n.note_type === "kechikish" && n.expected_time ? `≈ ${n.expected_time} da keladi`
    : n.object_time_from ? `${n.object_time_from}${n.object_time_to ? ` – ${n.object_time_to}` : ""}` : null;
  return { d, extra };
}

/** "Mening arizalarim" — xodim o'zi yozgan davomat arizalari va ular hozir kimda ekanligi. */
export default function MyNotesPage() {
  const [notes, setNotes] = useState<MyNote[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("barchasi");
  const [uploadFor, setUploadFor] = useState<MyNote | null>(null);

  const load = useCallback(() => {
    apiFetch<MyNote[]>("/attendance/notes/my-list")
      .then(setNotes)
      .catch(e => setError(e instanceof Error ? e.message : "Yuklab bo'lmadi"))
      .finally(() => setLoading(false));
  }, []);
  useEffect(() => { load(); }, [load]);
  const docWait = notes.filter(n => n.review_status === DOC_WAIT).length;

  const counts = useMemo(() => ({
    barchasi: notes.length,
    jarayonda: notes.filter(n => PENDING.includes(n.review_status)).length,
    sababli: notes.filter(n => n.review_status === "sababli").length,
    sababsiz: notes.filter(n => n.review_status === "sababsiz").length,
  }), [notes]);

  const shown = notes.filter(n =>
    filter === "barchasi" ? true : filter === "jarayonda" ? PENDING.includes(n.review_status) : n.review_status === filter);

  const FILTERS: { key: Filter; label: string }[] = [
    { key: "barchasi", label: "Barchasi" },
    { key: "jarayonda", label: "Ko'rib chiqilmoqda" },
    { key: "sababli", label: "Tasdiqlangan" },
    { key: "sababsiz", label: "Rad etilgan" },
  ];

  return (
    <div>
      <Header title="Mening arizalarim" subtitle="Davomat bo'yicha yozgan izoh va arizalaringiz — hozir kimda ekani bilan" />

      {docWait > 0 && (
        <div className="flex items-center gap-2.5 mb-4 px-4 py-3 text-sm" style={{ background: "rgba(255,140,66,0.12)", borderRadius: 14, color: "#B4560F" }}>
          <FileQuestion size={18} className="flex-shrink-0" />
          <span><b>{docWait} ta arizangizga asos hujjat so&apos;ralgan.</b> &quot;Hujjat yuklash&quot; tugmasini bosib rasm yoki hujjat yuklang — shundan keyin ariza qayta ko&apos;rib chiqiladi.</span>
        </div>
      )}

      <div className="flex flex-wrap gap-2 mb-4">
        {FILTERS.map(f => (
          <button key={f.key} onClick={() => setFilter(f.key)}
            className="px-4 py-2 text-sm font-bold transition-all"
            style={{
              background: filter === f.key ? "#0A1629" : "#FFFFFF",
              color: filter === f.key ? "#FFFFFF" : "#7D8592",
              borderRadius: 12, boxShadow: "0 4px 16px rgba(196,203,214,0.15)",
            }}>
            {f.label} ({counts[f.key]})
          </button>
        ))}
      </div>

      <div style={{ background: "#FFFFFF", borderRadius: 24, boxShadow: "0px 6px 58px rgba(196,203,214,0.103611)" }}>
        {loading ? (
          <div className="flex justify-center py-16"><Loader2 size={28} className="animate-spin" style={{ color: "#3F8CFF" }} /></div>
        ) : error ? (
          <p className="text-sm text-center py-12" style={{ color: "#FF5C5C" }}>{error}</p>
        ) : !shown.length ? (
          <div className="flex flex-col items-center py-16 gap-2">
            <Inbox size={34} style={{ color: "#C9D2E0" }} />
            <p className="text-sm font-bold" style={{ color: "#7D8592" }}>Ariza yo'q</p>
            <p className="text-xs" style={{ color: "#A8B0BD" }}>Davomat sahifasidagi "Ariza yozish" tugmasi orqali yuborasiz</p>
          </div>
        ) : (
          <>
            {/* Kompyuter — jadval */}
            <div className="hidden md:block overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr style={{ borderBottom: "1px solid #F4F9FD" }}>
                    {["#", "Turi", "Sana", "Sabab", "Yuborilgan", "Hozir kimda", "Bosqichlar"].map(h => (
                      <th key={h} className="px-4 py-3.5 text-left text-[11px] font-bold uppercase whitespace-nowrap" style={{ color: "#91929E", letterSpacing: "0.04em" }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {shown.map((n, i) => {
                    const { d, extra } = dates(n);
                    return (
                      <tr key={n.id} className="align-top" style={{ borderBottom: i < shown.length - 1 ? "1px solid #F4F9FD" : "none" }}>
                        <td className="px-4 py-4 text-sm font-bold" style={{ color: "#91929E" }}>{i + 1}</td>
                        <td className="px-4 py-4"><TypeBadge t={n.note_type} /></td>
                        <td className="px-4 py-4 whitespace-nowrap">
                          <p className="text-sm font-bold" style={{ color: "#0A1629" }}>{d}</p>
                          {extra && <p className="text-xs mt-0.5" style={{ color: "#91929E" }}>{extra}</p>}
                        </td>
                        <td className="px-4 py-4" style={{ maxWidth: 280 }}>
                          <p className="text-xs" style={{ color: "#3D4557", whiteSpace: "pre-wrap", wordBreak: "break-word" }}>{n.text || "—"}</p>
                          {n.file_name && <NoteFileLink noteId={n.id} name={n.file_name} />}
                          <NoteProofInfo n={n} />
                        </td>
                        <td className="px-4 py-4 text-xs whitespace-nowrap" style={{ color: "#7D8592" }}>{fmtDateTimeUz(n.created_at)}</td>
                        <td className="px-4 py-4" style={{ minWidth: 160 }}><NowWith n={n} onUpload={setUploadFor} /></td>
                        <td className="px-4 py-4" style={{ minWidth: 250 }}><Steps n={n} /></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Telefon — kartochkalar */}
            <div className="md:hidden flex flex-col">
              {shown.map((n, i) => {
                const { d, extra } = dates(n);
                return (
                  <div key={n.id} className="p-4 flex flex-col gap-3" style={{ borderBottom: i < shown.length - 1 ? "1px solid #F4F9FD" : "none" }}>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <TypeBadge t={n.note_type} />
                        <p className="text-sm font-bold mt-2" style={{ color: "#0A1629" }}>{d}</p>
                        {extra && <p className="text-xs" style={{ color: "#91929E" }}>{extra}</p>}
                      </div>
                      <NowWith n={n} onUpload={setUploadFor} />
                    </div>
                    {(n.text || n.file_name || n.doc_requested_at || n.review_comment) && (
                      <div>
                        {n.text && <p className="text-xs" style={{ color: "#3D4557", whiteSpace: "pre-wrap" }}>{n.text}</p>}
                        {n.file_name && <NoteFileLink noteId={n.id} name={n.file_name} />}
                        <NoteProofInfo n={n} />
                      </div>
                    )}
                    <div className="p-3" style={{ background: "#F8FAFF", borderRadius: 12 }}><Steps n={n} /></div>
                    <p className="text-[11px] flex items-center gap-1" style={{ color: "#A8B0BD" }}><Send size={11} /> {fmtDateTimeUz(n.created_at)}</p>
                  </div>
                );
              })}
            </div>
          </>
        )}
      </div>

      {uploadFor && <ProofModal n={uploadFor} onClose={() => setUploadFor(null)} onDone={() => { setUploadFor(null); load(); }} />}
    </div>
  );
}
