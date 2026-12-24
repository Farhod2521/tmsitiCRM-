"use client";

import { useState, useEffect } from "react";
import { X, Loader2, Send, CheckCircle2 } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface Preview { count: number; caption: string; images: string[]; }

/** Telegram HTML'dagi yagona teg — <b>. */
function Caption({ text }: { text: string }) {
  return (
    <p className="text-sm whitespace-pre-line" style={{ color: "#0A1629", lineHeight: 1.5 }}>
      {text.split(/<b>(.*?)<\/b>/g).map((part, i) => i % 2 ? <b key={i}>{part}</b> : part)}
    </p>
  );
}

/** Hisobot topshirmaganlar ro'yxati guruhda qanday ko'rinishini ko'rsatadi va yuboradi. */
export default function TelegramMissingModal({
  year, month, onClose,
}: { year: number; month: number; onClose: () => void }) {
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);
  const url = `/reports/submissions/telegram?year=${year}&month=${month}`;

  useEffect(() => {
    let stale = false;
    apiFetch<Preview>(url)
      .then(p => { if (!stale) setPreview(p); })
      .catch(e => { if (!stale) setError(e instanceof Error ? e.message : "Xatolik"); });
    return () => { stale = true; };
  }, [url]);

  async function send() {
    setSending(true);
    setError(null);
    try {
      await apiFetch(url, { method: "POST" });
      setSent(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Xatolik");
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ background: "rgba(10,22,41,0.55)", backdropFilter: "blur(3px)" }}
      onClick={sending ? undefined : onClose}>
      <div role="dialog" aria-modal="true" aria-label="Telegram guruhiga yuborish"
        className="w-full max-w-lg max-h-[92vh] flex flex-col"
        style={{ background: "#FFFFFF", borderRadius: 20, boxShadow: "0 20px 60px rgba(10,22,41,0.3)" }}
        onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between px-6 py-4 flex-shrink-0">
          <div>
            <h3 className="font-bold text-base" style={{ color: "#0A1629" }}>Telegram guruhiga yuborish</h3>
            <p className="text-xs mt-0.5" style={{ color: "#7D8592" }}>Guruhda xabar shunday ko&apos;rinadi</p>
          </div>
          <button onClick={onClose} disabled={sending} aria-label="Yopish"
            className="w-9 h-9 flex items-center justify-center hover:opacity-70" style={{ background: "#F4F9FD", borderRadius: 9 }}>
            <X size={15} style={{ color: "#7D8592" }} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-5" style={{ background: "#CFE0EE" }}>
          {preview && preview.count > 0 ? (
            <div className="overflow-hidden" style={{ background: "#FFFFFF", borderRadius: 16, maxWidth: 420, margin: "0 auto" }}>
              <div className="flex flex-col gap-0.5">
                {preview.images.map((src, i) => (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img key={i} src={src} alt={`Topshirmaganlar ro'yxati, ${i + 1}-sahifa`} className="w-full block" />
                ))}
              </div>
              <div className="px-4 py-3"><Caption text={preview.caption} /></div>
            </div>
          ) : preview ? (
            <div className="py-12 text-center">
              <CheckCircle2 size={34} style={{ color: "#00A578", margin: "0 auto" }} />
              <p className="font-bold text-sm mt-3" style={{ color: "#0A1629" }}>Hamma hisobot topshirgan</p>
            </div>
          ) : !error && (
            <div className="flex justify-center py-16">
              <Loader2 size={26} className="animate-spin" style={{ color: "#3F8CFF" }} />
            </div>
          )}
        </div>

        <div className="px-6 py-4 flex-shrink-0">
          {error && <p role="alert" className="text-sm font-bold mb-3" style={{ color: "#D93636" }}>{error}</p>}
          {sent ? (
            <div className="flex items-center justify-between gap-3">
              <p className="flex items-center gap-2 text-sm font-bold" style={{ color: "#008A64" }}>
                <CheckCircle2 size={17} /> Guruhga yuborildi
              </p>
              <button onClick={onClose} className="px-5 py-2.5 text-sm font-bold"
                style={{ background: "#F4F9FD", color: "#0A1629", borderRadius: 11 }}>Yopish</button>
            </div>
          ) : (
            <button onClick={send} disabled={!preview?.count || sending}
              className="w-full flex items-center justify-center gap-2 px-4 py-3 text-sm font-bold text-white hover:opacity-90 transition-opacity disabled:opacity-50"
              style={{ background: "#2481CC", borderRadius: 12 }}>
              {sending ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
              {sending ? "Yuborilmoqda..." : preview?.count ? `Guruhga yuborish (${preview.count} xodim)` : "Guruhga yuborish"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
