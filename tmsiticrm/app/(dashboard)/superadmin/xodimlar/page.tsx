"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import Header from "@/components/layout/Header";
import Badge from "@/components/ui/Badge";
import {
  Users, Plus, Search, Phone, Pencil, X, Loader2,
  Download, KeyRound, ChevronDown, CheckCircle2, Palmtree, Baby, UserCheck,
  Building2, FlaskConical, Car, Plane, GraduationCap, Stethoscope, Infinity as InfinityIcon,
  ArrowLeft, Laptop, Paperclip, WalletMinimal, Archive,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import PlannedStatusNote from "@/components/employees/PlannedStatusNote";
import { isFutureDate, applyStatusResult, type StatusResult } from "@/lib/employeeStatus";
import EmployeeFilesModal from "@/components/employees/EmployeeFilesModal";
import PositionPicker, { normPosition } from "@/components/employees/PositionPicker";
import ArchiveModal from "@/components/employees/ArchiveModal";

// ─── Types ───────────────────────────────────────────────────────────────────

interface ApiDept { id: number; name: string; dept_type: string; }
interface ApiEmp {
  id: number; full_name: string; position: string;
  department_id: number | null; work_rate: number; phone: string;
  work_start?: string | null; work_end?: string | null;   // 0,5 stavka: 09:00–13:00 yoki 14:00–18:00
  role: string; status: string; is_active: boolean;
  status_date_from?: string | null;
  status_date_to?: string | null;
  planned_status?: string | null;   // kelajakdagi holat (masalan, 05.10 dan mehnat ta'tili)
  planned_from?: string | null;
  planned_to?: string | null;
  department?: ApiDept | null;
  work_location: string;
  has_photo?: boolean;
}

const ROLE_LABEL: Record<string, string> = {
  superadmin: "Superadmin", direktor: "Direktor", zamdirektor: "Zamdirektor",
  bolim_boshligi: "Bo'lim boshlig'i", boshqarma_boshligi: "Boshqarma boshlig'i",
  xodim: "Xodim", kadr: "Kadr vakili", ijro: "Ijro vakili",
};
/** Tizimdagi huquqi lavozimidan bilinmasa — alohida ko'rsatiladi: "Kadr vakili" huquqli mutaxassis yoki
 *  lavozimi "Bo'lim boshlig'i", lekin huquqi oddiy xodimniki. Oddiy mutaxassisda — null. */
function roleNote(emp: ApiEmp): string | null {
  const label = ROLE_LABEL[emp.role] || emp.role;
  const position = normPosition(emp.position);
  if (position === normPosition(label)) return null;
  if (emp.role === "xodim" && position !== normPosition(ROLE_LABEL.bolim_boshligi)
    && position !== normPosition(ROLE_LABEL.boshqarma_boshligi)) return null;
  return label;
}
const ROLE_BADGE: Record<string, "primary" | "warning" | "success" | "gray"> = {
  superadmin: "primary", direktor: "primary", zamdirektor: "primary",
  bolim_boshligi: "primary", boshqarma_boshligi: "primary",
  kadr: "warning", ijro: "success", xodim: "gray",
};
const STATUS_LABEL: Record<string, string> = {
  faol: "Faol",
  otpuska: "Mehnat ta'tilida",
  dekret: "Dekretda",
  shafyor_farrosh: "Texnik xodimlar",
  xizmat_safarida: "Xizmat safarida",
  oquv_tatilida: "O'quv ta'tilida",
  mehnatga_layoqatsiz: "Mehnatga layoqatsiz (bolnichniy)",
  online: "Online ishlaydi",
  ish_haqisiz_tatil: "Ish haqisiz ta'til (BS)",
};
// faol — yashil; qolganlari — "faol emas"ni bildirib kulrang bo'ladi
const STATUS_BADGE: Record<string, "success" | "gray"> = {
  faol: "success", otpuska: "gray", dekret: "gray", shafyor_farrosh: "gray",
  xizmat_safarida: "gray", oquv_tatilida: "gray", mehnatga_layoqatsiz: "gray", online: "gray", ish_haqisiz_tatil: "gray",
};

// needsRange: true bo'lgan statuslar tanlanganda "sanadan / sanagacha" so'raladi —
// shu sana o'tgach xodim backendda avtomatik "faol"ga qaytariladi.
const STATUS_MENU: { status: string; label: string; icon: typeof UserCheck; color: string; bg: string; needsRange: boolean }[] = [
  { status: "faol",                 label: "Faol holatga qaytarish",           icon: UserCheck,     color: "#00C48C", bg: "rgba(0,196,140,0.1)",  needsRange: false },
  { status: "otpuska",              label: "Mehnat ta'tiliga chiqarish",       icon: Palmtree,      color: "#7D8592", bg: "rgba(125,133,146,0.1)", needsRange: true  },
  { status: "dekret",               label: "Dekretga chiqarish",               icon: Baby,          color: "#7D8592", bg: "rgba(125,133,146,0.1)", needsRange: false },
  { status: "xizmat_safarida",      label: "Xizmat safariga yuborish",         icon: Plane,         color: "#3F8CFF", bg: "rgba(63,140,255,0.1)",  needsRange: true  },
  { status: "oquv_tatilida",        label: "O'quv ta'tiliga chiqarish",        icon: GraduationCap, color: "#6D5DD3", bg: "rgba(109,93,211,0.1)",  needsRange: true  },
  { status: "online",               label: "Online ishlashga o'tkazish",       icon: Laptop,        color: "#15C0E6", bg: "rgba(21,192,230,0.1)",  needsRange: true  },
  { status: "mehnatga_layoqatsiz",  label: "Mehnatga layoqatsiz (bolnichniy)", icon: Stethoscope,   color: "#FF5C5C", bg: "rgba(255,92,92,0.1)",   needsRange: true  },
  { status: "ish_haqisiz_tatil",    label: "Ish haqisiz ta'til (BS)",          icon: WalletMinimal, color: "#E07A1F", bg: "rgba(255,140,66,0.12)", needsRange: true  },
  { status: "shafyor_farrosh",      label: "Texnik xodimlarga o'tkazish",      icon: Car,           color: "#7D8592", bg: "rgba(125,133,146,0.1)", needsRange: false },
];

function fmtDateUz(iso: string) {
  const [y, m, d] = iso.split("-");
  return `${d}.${m}.${y}`;
}

function daysLeftFor(dateTo: string): number {
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const to = new Date(dateTo + "T00:00:00");
  return Math.ceil((to.getTime() - today.getTime()) / 86400000);
}

const WORK_LOCATION_MENU = [
  { value: "vazirlik",     label: "Vazirlik",     icon: Building2,     color: "#3F8CFF", bg: "rgba(63,140,255,0.1)"  },
  { value: "labaratoriya", label: "Labaratoriya", icon: FlaskConical,  color: "#6D5DD3", bg: "rgba(109,93,211,0.1)" },
];

function mkAvatar(n: string) {
  return n.split(" ").filter(Boolean).map(w => w[0]).join("").toUpperCase().slice(0, 2);
}

// ─── Holatni o'zgartirish dropdowni ───────────────────────────────────────────

function StatusMenu({ emp, onChanged }: {
  emp: ApiEmp;
  onChanged: (id: number, status: string, dateFrom: string | null, dateTo: string | null, res?: StatusResult) => void;
}) {
  const [open,    setOpen]    = useState(false);
  const [saving,  setSaving]  = useState(false);
  const [pending, setPending] = useState<null | { status: string; label: string }>(null);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo,   setDateTo]   = useState("");
  const ref = useRef<HTMLDivElement>(null);

  function closeAll() {
    setOpen(false);
    setPending(null);
    setDateFrom("");
    setDateTo("");
  }

  useEffect(() => {
    function onClick(e: MouseEvent) { if (ref.current && !ref.current.contains(e.target as Node)) closeAll(); }
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, []);

  async function assign(status: string, df: string | null, dt: string | null) {
    setSaving(true);
    try {
      const res = await apiFetch<StatusResult>(`/employees/${emp.id}/set-status`, {
        method: "PATCH",
        body: JSON.stringify({ status, date_from: df, date_to: dt }),
      });
      onChanged(emp.id, res.status, res.status_date_from, res.status_date_to, res);
      closeAll();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Xatolik yuz berdi");
    } finally {
      setSaving(false);
    }
  }

  function pick(s: typeof STATUS_MENU[number]) {
    if (s.needsRange) setPending({ status: s.status, label: s.label });
    else assign(s.status, null, null);
  }

  return (
    <div ref={ref} className="relative inline-block">
      <button onClick={() => setOpen(v => !v)} className="hover:opacity-80 transition-opacity">
        <Badge label={STATUS_LABEL[emp.status] || emp.status} variant={STATUS_BADGE[emp.status] || "gray"} />
      </button>
      {open && (
        <div className="absolute left-0 top-8 z-30 w-64 py-1.5"
          style={{ background: "#FFFFFF", borderRadius: 12, boxShadow: "0 12px 32px rgba(10,22,41,0.16)", border: "1px solid #F4F9FD" }}>
          {!pending ? (
            STATUS_MENU.filter(s => s.status !== emp.status).map(s => {
              const Icon = s.icon;
              return (
                <button key={s.status} onClick={() => pick(s)} disabled={saving}
                  className="w-full flex items-center gap-2.5 px-3 py-2 hover:bg-[#F8FAFF] transition-colors disabled:opacity-50">
                  <div className="w-7 h-7 flex-shrink-0 flex items-center justify-center" style={{ background: s.bg, borderRadius: 8 }}>
                    {saving ? <Loader2 size={12} className="animate-spin" style={{ color: s.color }} /> : <Icon size={13} style={{ color: s.color }} />}
                  </div>
                  <span className="text-xs font-semibold text-left" style={{ color: "#0A1629" }}>{s.label}</span>
                </button>
              );
            })
          ) : (
            <div className="px-3 py-3">
              <button onClick={() => setPending(null)} className="flex items-center gap-1 mb-2.5 text-[11px] font-bold" style={{ color: "#91929E" }}>
                <ArrowLeft size={12} /> Orqaga
              </button>
              <p className="text-xs font-bold mb-2.5" style={{ color: "#0A1629" }}>{pending.label}</p>
              <label className="text-[11px] font-bold block mb-1" style={{ color: "#91929E" }}>Sanadan</label>
              <input type="date" value={dateFrom} onChange={e => setDateFrom(e.target.value)}
                className="w-full mb-2.5 px-2.5 py-2 text-xs font-bold outline-none"
                style={{ background: "#F4F9FD", borderRadius: 8, border: "1px solid #EEF2FF", color: "#0A1629" }} />
              <label className="text-[11px] font-bold block mb-1" style={{ color: "#91929E" }}>Sanagacha</label>
              <input type="date" value={dateTo} min={dateFrom || undefined} onChange={e => setDateTo(e.target.value)}
                className="w-full mb-3 px-2.5 py-2 text-xs font-bold outline-none"
                style={{ background: "#F4F9FD", borderRadius: 8, border: "1px solid #EEF2FF", color: "#0A1629" }} />
              {isFutureDate(dateFrom) && (
                <p className="text-[11px] mb-2.5 leading-snug font-semibold" style={{ color: "#B4780C" }}>
                  📅 Boshlanish sanasi kelajakda — xodim hozircha joriy holatida qoladi, shu sanadan avtomatik o&apos;tadi.
                </p>
              )}
              <div className="flex gap-2">
                <button onClick={closeAll} className="flex-1 py-2 text-xs font-bold" style={{ background: "#F4F9FD", color: "#7D8592", borderRadius: 8 }}>
                  Bekor qilish
                </button>
                <button
                  onClick={() => dateFrom && dateTo && assign(pending.status, dateFrom, dateTo)}
                  disabled={!dateFrom || !dateTo || saving}
                  className="flex-1 flex items-center justify-center py-2 text-xs font-bold text-white disabled:opacity-50"
                  style={{ background: "#3F8CFF", borderRadius: 8 }}>
                  {saving ? <Loader2 size={13} className="animate-spin" /> : "Tasdiqlash"}
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ─── Ish joyini o'zgartirish dropdowni ────────────────────────────────────────

function WorkLocationMenu({ emp, onChanged }: { emp: ApiEmp; onChanged: (id: number, work_location: string) => void }) {
  const [open,   setOpen]   = useState(false);
  const [saving, setSaving] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const current = WORK_LOCATION_MENU.find(w => w.value === emp.work_location) ?? WORK_LOCATION_MENU[0];
  const CurrentIcon = current.icon;

  useEffect(() => {
    function onClick(e: MouseEvent) { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); }
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, []);

  async function assign(work_location: string) {
    setSaving(true);
    try {
      await apiFetch(`/employees/${emp.id}/set-work-location`, { method: "PATCH", body: JSON.stringify({ work_location }) });
      onChanged(emp.id, work_location);
      setOpen(false);
    } catch (err) {
      alert(err instanceof Error ? err.message : "Xatolik yuz berdi");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div ref={ref} className="relative inline-block">
      <button onClick={() => setOpen(v => !v)} disabled={saving}
        className="flex items-center gap-1.5 text-xs font-bold px-2.5 py-1.5 hover:opacity-80 transition-opacity disabled:opacity-50"
        style={{ background: current.bg, color: current.color, borderRadius: 8 }}>
        {saving ? <Loader2 size={12} className="animate-spin" /> : <CurrentIcon size={12} />}
        {current.label}
        <ChevronDown size={12} />
      </button>
      {open && (
        <div className="absolute left-0 top-9 z-30 w-48 py-1.5"
          style={{ background: "#FFFFFF", borderRadius: 12, boxShadow: "0 12px 32px rgba(10,22,41,0.16)", border: "1px solid #F4F9FD" }}>
          {WORK_LOCATION_MENU.filter(w => w.value !== emp.work_location).map(w => {
            const Icon = w.icon;
            return (
              <button key={w.value} onClick={() => assign(w.value)} disabled={saving}
                className="w-full flex items-center gap-2.5 px-3 py-2 hover:bg-[#F8FAFF] transition-colors disabled:opacity-50">
                <div className="w-7 h-7 flex-shrink-0 flex items-center justify-center" style={{ background: w.bg, borderRadius: 8 }}>
                  <Icon size={13} style={{ color: w.color }} />
                </div>
                <span className="text-xs font-semibold text-left" style={{ color: "#0A1629" }}>{w.label}</span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ─── Xodim qo'shish / tahrirlash modali ───────────────────────────────────────

function EmpFormModal({ emp, depts, onClose, onSaved }: {
  emp: ApiEmp | null; depts: ApiDept[]; onClose: () => void; onSaved: (id: number, password: string | null) => void;
}) {
  const isEdit = !!emp;
  const [saving, setSaving] = useState(false);
  const [error,  setError]  = useState<string | null>(null);
  const [form, setForm] = useState({
    full_name:     emp?.full_name ?? "",
    position:      emp?.position ?? "",
    department_id: emp?.department_id ?? null as number | null,
    work_rate:     emp?.work_rate ?? 1.0,
    work_start:    emp?.work_start ?? "09:00",
    work_end:      emp?.work_end ?? "13:00",
    phone:         emp?.phone ?? "",
    role:          emp?.role ?? "xodim",
    password:      "",
  });

  const isHalf = form.work_rate > 0 && form.work_rate <= 0.5;

  function setF<K extends keyof typeof form>(k: K, v: (typeof form)[K]) {
    setForm(p => ({ ...p, [k]: v }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!form.position.trim()) {
      setError("Lavozimni tanlang");
      return;
    }
    if (!isEdit && !form.password) {
      setError("Yangi xodim uchun parol kiritish shart");
      return;
    }
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        full_name: form.full_name,
        position: form.position,
        department_id: form.department_id,
        work_rate: form.work_rate,
        phone: form.phone,
        // Ish vaqti faqat 0,5 stavkada; to'liq stavkada — 09:00–18:00 (bo'sh)
        work_start: isHalf ? form.work_start : null,
        work_end: isHalf ? form.work_end : null,
      };
      if (isHalf && !(form.work_start < form.work_end)) {
        setError("Ish vaqti: boshlanishi tugashidan oldin bo'lishi kerak");
        setSaving(false);
        return;
      }
      if (form.password) payload.password = form.password;
      if (isEdit) {
        await apiFetch(`/employees/${emp!.id}`, { method: "PUT", body: JSON.stringify(payload) });
        onSaved(emp!.id, form.password || null);
      } else {
        const created = await apiFetch<ApiEmp>("/employees/", { method: "POST", body: JSON.stringify({ ...payload, role: form.role }) });
        onSaved(created.id, form.password);
      }
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Xatolik yuz berdi");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ background: "rgba(10,22,41,0.5)", backdropFilter: "blur(3px)" }}
      onClick={onClose}>
      <div className="w-full max-w-lg max-h-[90vh] flex flex-col"
        style={{ background: "#FFFFFF", borderRadius: 20, boxShadow: "0 20px 60px rgba(10,22,41,0.25)" }}
        onClick={e => e.stopPropagation()}>

        <div className="flex items-center justify-between px-6 py-4 flex-shrink-0" style={{ borderBottom: "1px solid #F4F9FD" }}>
          <h2 className="font-bold text-lg" style={{ color: "#0A1629" }}>
            {isEdit ? "Xodimni tahrirlash" : "Yangi xodim qo'shish"}
          </h2>
          <button onClick={onClose} className="w-9 h-9 flex items-center justify-center hover:opacity-70"
            style={{ background: "#F4F9FD", borderRadius: 10 }}>
            <X size={16} style={{ color: "#7D8592" }} />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="flex-1 overflow-y-auto px-6 py-5 flex flex-col gap-4">
          {error && (
            <div className="px-3 py-2 text-xs font-bold" style={{ background: "rgba(255,92,92,0.1)", color: "#FF5C5C", borderRadius: 8 }}>
              {error}
            </div>
          )}

          <div>
            <label className="text-xs font-bold mb-2 block" style={{ color: "#91929E" }}>Ism familiyasi *</label>
            <input required value={form.full_name} onChange={e => setF("full_name", e.target.value)}
              className="w-full px-4 py-3 text-sm font-bold outline-none"
              style={{ background: "#F4F9FD", borderRadius: 12, border: "1.5px solid #EEF2FF", color: "#0A1629" }} />
          </div>

          <PositionPicker value={form.position} current={emp?.position ?? ""} onChange={v => setF("position", v)} />

          <div>
            <label className="text-xs font-bold mb-2 block" style={{ color: "#91929E" }}>Bo'lim</label>
            <div className="relative">
              <select value={form.department_id ?? ""} onChange={e => setF("department_id", e.target.value ? Number(e.target.value) : null)}
                className="w-full appearance-none px-4 py-3 text-sm font-bold outline-none"
                style={{ background: "#F4F9FD", borderRadius: 12, border: "1.5px solid #EEF2FF", color: form.department_id ? "#0A1629" : "#91929E" }}>
                <option value="">Tanlanmagan</option>
                {depts.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
              <ChevronDown size={15} className="absolute right-3 top-3.5 pointer-events-none" style={{ color: "#91929E" }} />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-bold mb-2 block" style={{ color: "#91929E" }}>Telefon raqami (login) *</label>
              <input required value={form.phone} onChange={e => setF("phone", e.target.value)}
                placeholder="+998901234567" className="w-full px-4 py-3 text-sm font-bold outline-none"
                style={{ background: "#F4F9FD", borderRadius: 12, border: "1.5px solid #EEF2FF", color: "#0A1629" }} />
            </div>
            <div>
              <label className="text-xs font-bold mb-2 block" style={{ color: "#91929E" }}>Ish stavkasi</label>
              <input type="number" step="0.1" min="0" max="2" value={form.work_rate}
                onChange={e => setF("work_rate", Number(e.target.value))}
                className="w-full px-4 py-3 text-sm font-bold outline-none"
                style={{ background: "#F4F9FD", borderRadius: 12, border: "1.5px solid #EEF2FF", color: "#0A1629" }} />
            </div>
          </div>

          {isHalf && (
            <div className="p-4" style={{ background: "#F7FAFF", borderRadius: 14, border: "1.5px dashed #CFE0FF" }}>
              <label className="text-xs font-bold mb-2 block" style={{ color: "#3F8CFF" }}>Ish vaqti (0,5 stavka — 4 soat)</label>
              <div className="flex flex-wrap gap-2 mb-3">
                {[["09:00", "13:00", "Ertalabki"], ["14:00", "18:00", "Tushdan keyin"]].map(([a, b, l]) => {
                  const on = form.work_start === a && form.work_end === b;
                  return (
                    <button type="button" key={a} onClick={() => { setF("work_start", a); setF("work_end", b); }}
                      className="px-3.5 py-2 text-xs font-bold"
                      style={{ borderRadius: 10, background: on ? "#3F8CFF" : "#FFFFFF", color: on ? "#FFFFFF" : "#3D4557", border: "1.5px solid " + (on ? "#3F8CFF" : "#E4EAF5") }}>
                      {l}: {a}–{b}
                    </button>
                  );
                })}
              </div>
              <div className="grid grid-cols-2 gap-3">
                {([["work_start", "Boshlanishi"], ["work_end", "Tugashi"]] as const).map(([k, l]) => (
                  <div key={k}>
                    <span className="text-[11px] font-semibold block mb-1" style={{ color: "#91929E" }}>{l}</span>
                    <input type="time" value={form[k]} onChange={e => setF(k, e.target.value)}
                      className="w-full px-4 py-2.5 text-sm font-bold outline-none"
                      style={{ background: "#FFFFFF", borderRadius: 12, border: "1.5px solid #EEF2FF", color: "#0A1629" }} />
                  </div>
                ))}
              </div>
              <p className="text-[11px] mt-2" style={{ color: "#7D8592" }}>Kechikish shu boshlanish vaqtidan hisoblanadi, tabelda kun — 4 soat.</p>
            </div>
          )}

          {!isEdit && (
            <div>
              <label className="text-xs font-bold mb-2 block" style={{ color: "#91929E" }}>Boshlang'ich rol</label>
              <div className="relative">
                <select value={form.role} onChange={e => setF("role", e.target.value)}
                  className="w-full appearance-none px-4 py-3 text-sm font-bold outline-none"
                  style={{ background: "#F4F9FD", borderRadius: 12, border: "1.5px solid #EEF2FF", color: "#0A1629" }}>
                  {Object.entries(ROLE_LABEL).map(([v, label]) => <option key={v} value={v}>{label}</option>)}
                </select>
                <ChevronDown size={15} className="absolute right-3 top-3.5 pointer-events-none" style={{ color: "#91929E" }} />
              </div>
            </div>
          )}

          <div>
            <label className="text-xs font-bold mb-2 block" style={{ color: "#91929E" }}>
              {isEdit ? "Yangi parol (o'zgartirish uchun to'ldiring)" : "Parol *"}
            </label>
            <input type="text" value={form.password} onChange={e => setF("password", e.target.value)}
              placeholder={isEdit ? "Bo'sh qoldirilsa, parol o'zgarmaydi" : "Parol kiriting"}
              className="w-full px-4 py-3 text-sm font-bold outline-none"
              style={{ background: "#F4F9FD", borderRadius: 12, border: "1.5px solid #EEF2FF", color: "#0A1629" }} />
          </div>
        </form>

        <div className="flex items-center gap-3 px-6 py-4 flex-shrink-0" style={{ borderTop: "1px solid #F4F9FD" }}>
          <button onClick={onClose} className="flex-1 py-3 text-sm font-bold"
            style={{ background: "#F4F9FD", color: "#7D8592", borderRadius: 12 }}>
            Bekor qilish
          </button>
          <button onClick={handleSubmit} disabled={saving}
            className="flex-1 flex items-center justify-center gap-2 py-3 text-sm font-bold text-white disabled:opacity-60"
            style={{ background: "#3F8CFF", borderRadius: 12 }}>
            {saving ? <Loader2 size={16} className="animate-spin" /> : null}
            Saqlash
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── Asosiy sahifa ─────────────────────────────────────────────────────────────

// ─── Delete confirm modal ────────────────────────────────────────────────────

function ConfirmDeleteModal({ emp, deleting, error, onCancel, onConfirm }: {
  emp: ApiEmp; deleting: boolean; error: string | null;
  onCancel: () => void; onConfirm: () => void;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onCancel(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onCancel]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ background: "rgba(10,22,41,0.5)", backdropFilter: "blur(3px)" }}
      onClick={onCancel}>
      <div className="w-full max-w-md"
        style={{ background: "#FFFFFF", borderRadius: 20, boxShadow: "0 20px 60px rgba(10,22,41,0.25)" }}
        onClick={e => e.stopPropagation()}>
        <div className="px-6 pt-6 pb-2 flex flex-col items-center text-center">
          <div className="w-14 h-14 flex items-center justify-center mb-4"
            style={{ background: "rgba(255,92,92,0.12)", borderRadius: 16 }}>
            <Archive size={26} style={{ color: "#FF5C5C" }} />
          </div>
          <h2 className="font-bold text-lg" style={{ color: "#0A1629" }}>
            Haqiqatan ham o&apos;chirasizmi?
          </h2>
          <p className="text-sm mt-2" style={{ color: "#7D8592" }}>
            <span className="font-bold" style={{ color: "#0A1629" }}>{emp.full_name}</span>
            {emp.position ? <> — {emp.position}</> : null} xodimlar ro&apos;yxatidan olinib, arxivga o&apos;tkaziladi.
          </p>
        </div>

        <div className="mx-6 mt-3 px-4 py-3 text-xs space-y-1.5"
          style={{ background: "#F4F9FD", borderRadius: 12, color: "#7D8592" }}>
          <p><b style={{ color: "#FF5C5C" }}>Yopiladi:</b> tizimga kirish, Telegram bot, ro&apos;yxatlar va ish staji jadvali.</p>
          <p><b style={{ color: "#00C48C" }}>Saqlanib qoladi:</b> davomat, KPI ballari, tabel, ijro topshiriqlari va hujjatlar — &quot;Arxiv&quot; bo&apos;limida ko&apos;rinadi, kerak bo&apos;lsa tiklanadi.</p>
        </div>

        {error && (
          <div className="mx-6 mt-3 px-4 py-2.5 text-sm"
            style={{ background: "rgba(255,92,92,0.1)", color: "#FF5C5C", borderRadius: 12 }}>
            {error}
          </div>
        )}

        <div className="flex gap-3 p-6">
          <button onClick={onCancel} disabled={deleting}
            className="flex-1 h-11 text-sm font-bold hover:opacity-80 transition-opacity disabled:opacity-50"
            style={{ background: "#F4F9FD", color: "#0A1629", borderRadius: 12 }}>
            Bekor qilish
          </button>
          <button onClick={onConfirm} disabled={deleting}
            className="flex-1 h-11 text-sm font-bold text-white flex items-center justify-center gap-2 hover:opacity-90 transition-opacity disabled:opacity-60"
            style={{ background: "#FF5C5C", borderRadius: 12, boxShadow: "0 8px 20px rgba(255,92,92,0.3)" }}>
            {deleting ? <Loader2 size={16} className="animate-spin" /> : <Archive size={16} />}
            Ha, arxivga o&apos;tkazish
          </button>
        </div>
      </div>
    </div>
  );
}

export default function XodimlarPage() {
  const [employees, setEmployees] = useState<ApiEmp[]>([]);
  const [depts,      setDepts]    = useState<ApiDept[]>([]);
  const [loading,    setLoading]  = useState(true);
  const [search,     setSearch]   = useState("");
  const [formEmp,    setFormEmp]  = useState<ApiEmp | null | "new">(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [exporting,  setExporting]  = useState(false);
  const [toast,      setToast]      = useState<string | null>(null);
  const [filesFor,   setFilesFor]   = useState<ApiEmp | null>(null);
  const [deleteFor,  setDeleteFor]  = useState<ApiEmp | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [archiveOpen, setArchiveOpen] = useState(false);
  // Xodimlarning joriy (qaytarib olingan) parollari — faqat superadmin ko'radi.
  // Parol bazada saqlanmagan bo'lsa — null (jadvalda "Saqlanmagan").
  const [passwords,  setPasswords]  = useState<Record<number, string | null>>({});
  const [passwordState, setPasswordState] = useState<"loading" | "ready" | "error">("loading");
  // Rasmlar alohida, asosiy ro'yxatdan keyin (bosqichma-bosqich) yuklanadi —
  // aks holda har bir so'rovda barcha selfi-rasmlar og'irlik qilib sahifani sekinlashtiradi.
  const [photos, setPhotos] = useState<Record<number, string>>({});

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 3000);
    return () => clearTimeout(t);
  }, [toast]);

  const loadPhotos = useCallback((emps: ApiEmp[]) => {
    emps.filter(e => e.has_photo).forEach(e => {
      apiFetch<{ photo_base64: string | null }>(`/employees/${e.id}/photo`)
        .then(res => { if (res.photo_base64) setPhotos(prev => ({ ...prev, [e.id]: res.photo_base64! })); })
        .catch(() => {});
    });
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [e, d] = await Promise.all([
        apiFetch<ApiEmp[]>("/employees/"),
        apiFetch<ApiDept[]>("/departments/"),
      ]);
      loadPhotos(e);
      setEmployees(e);
      setDepts(d);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  // Alohida yuklanadi: birinchi so'rov sekin bo'lishi mumkin, jadval uni kutib turmasin
  useEffect(() => {
    apiFetch<{ id: number; password: string | null }[]>("/employees/passwords")
      .then(p => {
        setPasswords(prev => ({ ...Object.fromEntries(p.map(x => [x.id, x.password])), ...prev }));
        setPasswordState("ready");
      })
      .catch(() => setPasswordState("error"));
  }, []);

  async function handleDelete(id: number) {
    setDeletingId(id);
    setDeleteError(null);
    try {
      await apiFetch(`/employees/${id}`, { method: "DELETE" });
      setEmployees(prev => prev.filter(e => e.id !== id));
      setDeleteFor(null);
      setToast("Xodim arxivga o'tkazildi");
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : "Arxivlashda xatolik");
    } finally {
      setDeletingId(null);
    }
  }

  function handleStatusChange(id: number, status: string, dateFrom: string | null, dateTo: string | null, res?: StatusResult) {
    setEmployees(prev => prev.map(e => e.id !== id ? e
      : res ? applyStatusResult(e, res)
      : { ...e, status, is_active: status === "faol" || e.role === "superadmin", status_date_from: dateFrom, status_date_to: dateTo }));
  }

  function handleWorkLocationChange(id: number, work_location: string) {
    setEmployees(prev => prev.map(e => e.id === id ? { ...e, work_location } : e));
  }

  function handleFormSaved(id: number, password: string | null) {
    if (password) setPasswords(prev => ({ ...prev, [id]: password }));
    load();
  }

  const filtered = employees.filter(e =>
    e.full_name.toLowerCase().includes(search.toLowerCase()) ||
    e.position.toLowerCase().includes(search.toLowerCase()) ||
    e.phone.includes(search)
  );

  const stats = [
    { label: "Jami xodimlar", value: employees.length, color: "#3F8CFF", bg: "rgba(63,140,255,0.1)" },
    { label: "Faol xodimlar", value: employees.filter(e => e.status === "faol").length, color: "#00C48C", bg: "rgba(0,196,140,0.1)" },
    { label: "Faol emas", value: employees.filter(e => e.status !== "faol").length, color: "#FFBD21", bg: "rgba(255,189,33,0.1)" },
    { label: "Bo'limlar soni", value: depts.length, color: "#6D5DD3", bg: "rgba(109,93,211,0.1)" },
  ];

  async function exportDocx() {
    setExporting(true);
    try {
      const {
        Document, Packer, Paragraph, Table, TableRow, TableCell,
        TextRun, WidthType, AlignmentType, ShadingType,
      } = await import("docx");

      const headerCells = ["#", "F.I.Sh.", "Lavozim", "Bo'lim", "Telefon", "Parol", "Rol", "Holat"];
      const tableRows = [
        new TableRow({
          tableHeader: true,
          children: headerCells.map(h => new TableCell({
            shading: { fill: "3F8CFF", type: ShadingType.SOLID, color: "auto" },
            children: [new Paragraph({
              alignment: AlignmentType.CENTER,
              children: [new TextRun({ text: h, bold: true, color: "FFFFFF", size: 18 })],
            })],
          })),
        }),
      ];

      filtered.forEach((e, i) => {
        const cells = [
          String(i + 1), e.full_name, e.position,
          e.department?.name || "—", e.phone, passwords[e.id] || "—",
          ROLE_LABEL[e.role] || e.role, STATUS_LABEL[e.status] || e.status,
        ];
        tableRows.push(new TableRow({
          children: cells.map((text, ci) => new TableCell({
            children: [new Paragraph({
              alignment: ci === 1 || ci === 2 ? AlignmentType.LEFT : AlignmentType.CENTER,
              children: [new TextRun({ text, size: 18 })],
            })],
          })),
        }));
      });

      const doc = new Document({
        sections: [{
          children: [
            new Paragraph({
              children: [new TextRun({ text: "Xodimlar ro'yxati", bold: true, size: 32 })],
              spacing: { after: 80 },
            }),
            new Paragraph({
              children: [new TextRun({ text: `Jami: ${filtered.length} xodim`, italics: true, size: 20, color: "777777" })],
              spacing: { after: 120 },
            }),
            new Paragraph({
              children: [new TextRun({
                text: "Eslatma: paroli tizimda saqlanmagan xodimlar uchun \"—\" chiqadi.",
                italics: true, size: 16, color: "AA6600",
              })],
              spacing: { after: 260 },
            }),
            new Table({ rows: tableRows, width: { size: 100, type: WidthType.PERCENTAGE } }),
          ],
        }],
      });
      const blob = await Packer.toBlob(doc);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `xodimlar-${new Date().toISOString().slice(0, 10)}.docx`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      alert(err instanceof Error ? err.message : "Eksport qilishda xatolik");
    } finally {
      setExporting(false);
    }
  }

  return (
    <div>
      <div className="flex items-center justify-between flex-wrap gap-3 mb-6">
        <Header title="Xodimlar" subtitle="Barcha xodimlar ro'yxati va ma'lumotlari" />
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-5 mb-6">
        {stats.map(s => (
          <div key={s.label} className="p-5 flex items-center gap-4"
            style={{ background: "#FFFFFF", boxShadow: "0px 6px 58px rgba(196,203,214,0.103611)", borderRadius: 24 }}>
            <div className="w-12 h-12 flex items-center justify-center flex-shrink-0" style={{ background: s.bg, borderRadius: 14 }}>
              <Users size={22} style={{ color: s.color }} />
            </div>
            <div>
              <p className="text-2xl font-bold" style={{ color: "#0A1629" }}>{s.value}</p>
              <p className="text-xs mt-0.5" style={{ color: "#91929E" }}>{s.label}</p>
            </div>
          </div>
        ))}
      </div>

      {/* Table Card */}
      <div className="p-6" style={{ background: "#FFFFFF", boxShadow: "0px 6px 58px rgba(196,203,214,0.103611)", borderRadius: 24 }}>
        <div className="flex items-center justify-between flex-wrap gap-3 mb-5">
          <div className="flex items-center gap-2 px-4 py-2.5" style={{ background: "#F4F9FD", borderRadius: 12, minWidth: 220 }}>
            <Search size={16} style={{ color: "#91929E" }} />
            <input type="text" placeholder="Xodim qidirish..." value={search} onChange={e => setSearch(e.target.value)}
              className="bg-transparent outline-none text-sm flex-1" style={{ color: "#0A1629" }} />
          </div>
          <div className="flex items-center gap-2">
            <button onClick={() => setArchiveOpen(true)}
              className="flex items-center gap-2 px-4 py-2.5 text-sm font-bold hover:opacity-80"
              style={{ background: "#F4F9FD", color: "#7D8592", borderRadius: 12 }}>
              <Archive size={16} />
              Arxiv
            </button>
            <button onClick={exportDocx} disabled={exporting}
              className="flex items-center gap-2 px-4 py-2.5 text-sm font-bold disabled:opacity-60"
              style={{ background: "#F4F9FD", color: "#7D8592", borderRadius: 12 }}>
              {exporting ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />}
              Word (.docx)
            </button>
            <button onClick={() => setFormEmp("new")}
              className="flex items-center gap-2 px-5 py-2.5 font-bold text-sm text-white"
              style={{ background: "#3F8CFF", borderRadius: 14, boxShadow: "0px 6px 12px rgba(63,140,255,0.263686)" }}>
              <Plus size={18} />
              Xodim qo'shish
            </button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr style={{ borderBottom: "2px solid #F4F9FD" }}>
                {["#", "Xodim", "Bo'lim", "Telefon", "Parol", "Lavozim", "Ish joyi", "Holat", "Muddat", "Tabel-buyruq hujjatlari", ""].map(h => (
                  <th key={h} className="text-left pb-4 text-xs font-bold uppercase"
                    style={{ color: "#91929E", letterSpacing: "0.05em", paddingRight: 16 }}>
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={11} className="py-16 text-center">
                  <Loader2 size={28} className="mx-auto animate-spin" style={{ color: "#3F8CFF" }} />
                </td></tr>
              ) : filtered.length === 0 ? (
                <tr><td colSpan={11} className="py-16 text-center">
                  <Users size={32} className="mx-auto mb-3" style={{ color: "#D9E3F0" }} />
                  <p className="text-sm font-bold" style={{ color: "#91929E" }}>Xodimlar topilmadi</p>
                </td></tr>
              ) : filtered.map((emp, i) => (
                <tr key={emp.id} style={{ borderBottom: "1px solid #F4F9FD" }} className="hover:bg-[#F4F9FD] transition-colors">
                  <td className="py-4 text-sm font-bold" style={{ color: "#91929E", paddingRight: 16 }}>{i + 1}</td>
                  <td className="py-4" style={{ paddingRight: 16 }}>
                    <div className="flex items-center gap-3">
                      {photos[emp.id] ? (
                        <img src={photos[emp.id]} alt={emp.full_name}
                          className="w-10 h-10 flex-shrink-0 object-cover"
                          style={{ borderRadius: 12 }} />
                      ) : (
                        <div className="w-10 h-10 flex-shrink-0 flex items-center justify-center font-bold text-white text-sm"
                          style={{ background: "#3F8CFF", borderRadius: 12 }}>
                          {mkAvatar(emp.full_name)}
                        </div>
                      )}
                      <div>
                        <p className="font-bold text-sm" style={{ color: "#0A1629" }}>{emp.full_name}</p>
                        <p className="text-xs" style={{ color: "#91929E" }}>{emp.position}</p>
                      </div>
                    </div>
                  </td>
                  <td className="py-4" style={{ paddingRight: 16 }}>
                    {emp.department ? (
                      <span className="text-xs font-bold px-2 py-1" style={{ color: "#3F8CFF", background: "rgba(63,140,255,0.1)", borderRadius: 8 }}>
                        {emp.department.name}
                      </span>
                    ) : (
                      <span className="text-xs" style={{ color: "#D9E3F0" }}>—</span>
                    )}
                  </td>
                  <td className="py-4" style={{ paddingRight: 16 }}>
                    <span className="flex items-center gap-1 text-xs font-bold" style={{ color: "#0A1629" }}>
                      <Phone size={11} /> {emp.phone}
                    </span>
                  </td>
                  <td className="py-4" style={{ paddingRight: 16 }}>
                    {passwords[emp.id] ? (
                      <span className="flex items-center gap-1 text-xs font-bold font-mono" style={{ color: "#0A1629" }}>
                        <KeyRound size={11} /> {passwords[emp.id]}
                      </span>
                    ) : (
                      <span className="flex items-center gap-1 text-xs" style={{ color: "#91929E" }}>
                        <KeyRound size={11} /> {passwordState === "loading" ? "Yuklanmoqda..." : passwordState === "error" ? "Yuklanmadi" : "Saqlanmagan"}
                      </span>
                    )}
                  </td>
                  <td className="py-4" style={{ paddingRight: 16 }}>
                    <Badge label={emp.position || ROLE_LABEL[emp.role] || emp.role} variant={ROLE_BADGE[emp.role] || "gray"} />
                    {roleNote(emp) && (
                      <p className="text-[11px] font-bold mt-1 whitespace-nowrap" style={{ color: "#7D8592" }}>Huquqi: {roleNote(emp)}</p>
                    )}
                  </td>
                  <td className="py-4" style={{ paddingRight: 16 }}>
                    <WorkLocationMenu emp={emp} onChanged={handleWorkLocationChange} />
                  </td>
                  <td className="py-4" style={{ paddingRight: 16 }}>
                    <StatusMenu emp={emp} onChanged={handleStatusChange} />
                  </td>
                  <td className="py-4" style={{ paddingRight: 16 }}>
                    {emp.status === "dekret" ? (
                      <span className="flex items-center gap-1.5 text-xs font-bold" style={{ color: "#7D8592" }}>
                        <InfinityIcon size={15} /> Cheksiz
                      </span>
                    ) : emp.status_date_from && emp.status_date_to ? (
                      <div>
                        <p className="text-xs font-bold whitespace-nowrap" style={{ color: "#0A1629" }}>
                          {fmtDateUz(emp.status_date_from)} — {fmtDateUz(emp.status_date_to)}
                        </p>
                        <p className="text-[11px] mt-0.5 font-bold whitespace-nowrap"
                          style={{ color: daysLeftFor(emp.status_date_to) <= 3 ? "#FF5C5C" : "#91929E" }}>
                          {daysLeftFor(emp.status_date_to) > 0
                            ? `${daysLeftFor(emp.status_date_to)} kunda ishga chiqadi`
                            : "Bugun ishga chiqadi"}
                        </p>
                      </div>
                    ) : !emp.planned_status ? (
                      <span className="text-xs" style={{ color: "#D9E3F0" }}>—</span>
                    ) : null}
                    <PlannedStatusNote emp={emp} />
                  </td>
                  <td className="py-4" style={{ paddingRight: 16 }}>
                    <button onClick={() => setFilesFor(emp)}
                      className="flex items-center gap-1.5 px-3 py-2 text-xs font-bold hover:opacity-80 transition-opacity"
                      style={{ background: "rgba(63,140,255,0.1)", color: "#3F8CFF", borderRadius: 8 }}>
                      <Paperclip size={13} /> Hujjatlar
                    </button>
                  </td>
                  <td className="py-4">
                    <div className="flex items-center gap-1">
                      <button onClick={() => setFormEmp(emp)} title="Tahrirlash"
                        className="w-8 h-8 flex items-center justify-center hover:opacity-80 transition-opacity"
                        style={{ background: "rgba(63,140,255,0.1)", borderRadius: 8 }}>
                        <Pencil size={14} style={{ color: "#3F8CFF" }} />
                      </button>
                      <button onClick={() => { setDeleteError(null); setDeleteFor(emp); }} title="Arxivga o'tkazish" disabled={deletingId === emp.id}
                        className="w-8 h-8 flex items-center justify-center hover:opacity-80 transition-opacity disabled:opacity-40"
                        style={{ background: "rgba(255,92,92,0.1)", borderRadius: 8 }}>
                        {deletingId === emp.id
                          ? <Loader2 size={14} className="animate-spin" style={{ color: "#FF5C5C" }} />
                          : <Archive size={14} style={{ color: "#FF5C5C" }} />}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between mt-5">
          <p className="text-sm" style={{ color: "#91929E" }}>Jami {filtered.length} ta xodim ko'rsatilmoqda</p>
        </div>
      </div>

      {formEmp !== null && (
        <EmpFormModal
          emp={formEmp === "new" ? null : formEmp}
          depts={depts}
          onClose={() => setFormEmp(null)}
          onSaved={handleFormSaved}
        />
      )}

      {filesFor && (
        <EmployeeFilesModal employeeId={filesFor.id} employeeName={filesFor.full_name} onClose={() => setFilesFor(null)} />
      )}

      {archiveOpen && (
        <ArchiveModal
          onClose={() => setArchiveOpen(false)}
          onRestored={() => { load(); setToast("Xodim arxivdan tiklandi"); }}
        />
      )}

      {deleteFor && (
        <ConfirmDeleteModal
          emp={deleteFor}
          deleting={deletingId === deleteFor.id}
          error={deleteError}
          onCancel={() => { if (deletingId === null) setDeleteFor(null); }}
          onConfirm={() => handleDelete(deleteFor.id)}
        />
      )}

      {toast && (
        <div className="fixed top-6 right-6 z-[100] flex items-center gap-2 px-4 py-3 text-sm font-bold text-white"
          style={{ background: "#00C48C", borderRadius: 12, boxShadow: "0 12px 32px rgba(0,196,140,0.35)" }}>
          <CheckCircle2 size={16} />
          {toast}
        </div>
      )}
    </div>
  );
}
