"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { Check, ChevronDown, Search, type LucideIcon } from "lucide-react";

export interface FilterOption { value: string; label: string; count?: number; color?: string; }

const SEARCH_FROM = 8;   // shundan ko'p variant bo'lsa — qidiruv maydoni chiqadi

/** Filtr ro'yxati. Bo'sh qiymat ("") — "Barchasi". Klaviatura: ↑ ↓ Enter Esc. */
export default function FilterSelect({ label, icon: Icon, value, onChange, options }: {
  label: string; icon: LucideIcon; value: string; onChange: (v: string) => void; options: FilterOption[];
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [cursor, setCursor] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const id = useId();

  const selected = options.find(o => o.value === value);
  const active = value !== "";
  const q = query.trim().toLowerCase();
  const items: FilterOption[] = q
    ? options.filter(o => o.label.toLowerCase().includes(q))
    : [{ value: "", label: "Barchasi" }, ...options];

  useEffect(() => {
    if (!open) return;
    const close = (e: PointerEvent) => { if (!root.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, [open]);

  useEffect(() => {
    if (open) list.current?.children[cursor]?.scrollIntoView({ block: "nearest" });
  }, [open, cursor]);

  function show() {
    setQuery("");
    setCursor(Math.max(0, options.findIndex(o => o.value === value) + 1));
    setOpen(true);
  }

  function choose(v: string) {
    onChange(v);
    setOpen(false);
    trigger.current?.focus();
  }

  function onKeyDown(e: KeyboardEvent) {
    if (!open) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); show(); }
      return;
    }
    if (e.key === "Escape") { setOpen(false); trigger.current?.focus(); }
    else if (e.key === "Tab") setOpen(false);
    else if (e.key === "ArrowDown") { e.preventDefault(); setCursor(c => Math.min(c + 1, items.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setCursor(c => Math.max(c - 1, 0)); }
    else if (e.key === "Enter") { e.preventDefault(); if (items[cursor]) choose(items[cursor].value); }
  }

  const cursorId = open && items[cursor] ? `${id}-${cursor}` : undefined;

  return (
    <div ref={root} className="relative min-w-0" onKeyDown={onKeyDown}>
      <span id={`${id}-label`} className="block text-xs font-bold mb-1.5" style={{ color: "#3D4557" }}>{label}</span>
      <button ref={trigger} type="button" onClick={() => (open ? setOpen(false) : show())}
        role="combobox" aria-haspopup="listbox" aria-controls={`${id}-list`} aria-expanded={open} aria-labelledby={`${id}-label ${id}-value`}
        aria-activedescendant={cursorId}
        className="w-full flex items-center gap-2.5 px-3 text-sm text-left outline-none transition-colors focus-visible:ring-2 focus-visible:ring-[#3F8CFF]/40"
        style={{
          height: 44, borderRadius: 12,
          border: `1px solid ${open || active ? "#3F8CFF" : "#D5DFEC"}`,
          background: active ? "#F0F6FF" : "#FFFFFF",
          boxShadow: open ? "0 0 0 3px rgba(63,140,255,0.15)" : undefined,
        }}>
        <Icon size={18} className="flex-shrink-0" style={{ color: open || active ? "#1F66E5" : "#5B6475" }} />
        <span id={`${id}-value`} className="flex-1 truncate" style={{ color: "#0A1629", fontWeight: active ? 700 : 500 }}>
          {selected?.label ?? "Barchasi"}
        </span>
        <ChevronDown size={16} className="flex-shrink-0"
          style={{ color: "#5B6475", transform: open ? "rotate(180deg)" : "none", transition: "transform 0.15s" }} />
      </button>

      {open && (
        <div className="absolute left-0 z-30 mt-2 p-1.5 w-full sm:w-max sm:min-w-full"
          style={{ maxWidth: "min(400px, calc(100vw - 48px))", background: "#FFFFFF", borderRadius: 14, border: "1px solid #E3EAF5", boxShadow: "0 14px 36px rgba(30,55,100,0.18)" }}>
          {options.length > SEARCH_FROM && (
            <label className="flex items-center gap-2 px-3 mb-1.5" style={{ height: 38, background: "#F4F8FD", borderRadius: 10 }}>
              <Search size={15} className="flex-shrink-0" style={{ color: "#7D8592" }} />
              <input autoFocus value={query} onChange={e => { setQuery(e.target.value); setCursor(0); }}
                placeholder="Qidirish..." aria-label={`${label}: qidirish`} aria-controls={`${id}-list`} aria-activedescendant={cursorId}
                className="w-full bg-transparent text-sm outline-none" style={{ color: "#0A1629" }} />
            </label>
          )}
          <ul ref={list} id={`${id}-list`} role="listbox" aria-labelledby={`${id}-label`} className="overflow-y-auto" style={{ maxHeight: 300 }}>
            {items.map((o, i) => {
              const isSelected = o.value === value;
              return (
                <li key={o.value} id={`${id}-${i}`} role="option" aria-selected={isSelected}
                  onClick={() => choose(o.value)} onPointerMove={() => setCursor(i)}
                  className="flex items-center gap-2.5 px-3 py-2.5 text-sm cursor-pointer"
                  style={{
                    borderRadius: 10, lineHeight: 1.35,
                    background: isSelected ? "#E5EFFF" : i === cursor ? "#F4F8FD" : undefined,
                    color: isSelected ? "#1F66E5" : "#24304A", fontWeight: isSelected ? 700 : 500,
                  }}>
                  {o.color && <span className="w-2 h-2 rounded-full flex-shrink-0" style={{ background: o.color }} />}
                  <span className="flex-1">{o.label}</span>
                  {o.count !== undefined && (
                    <span className="text-xs font-bold px-2 py-0.5 flex-shrink-0"
                      style={{ background: isSelected ? "#FFFFFF" : "#EEF3F9", color: o.color ?? "#5B6475", borderRadius: 8 }}>{o.count}</span>
                  )}
                  <Check size={16} className="flex-shrink-0" style={{ visibility: isSelected ? "visible" : "hidden" }} />
                </li>
              );
            })}
          </ul>
          {items.length === 0 && <p className="px-3 py-4 text-sm text-center" style={{ color: "#7D8592" }}>Topilmadi</p>}
        </div>
      )}
    </div>
  );
}
