"use client";

import NoteFileLink from "@/components/attendance/NoteFileLink";
import { fmtDateTimeUz } from "@/lib/datetime";
import { FileCheck2, FileQuestion, XCircle } from "lucide-react";

export interface NoteProofFields {
  id: number;
  review_status: string;
  review_comment?: string | null;
  doc_request_comment?: string | null;
  doc_requested_by_nomi?: string | null;
  doc_requested_at?: string | null;
  proof_file_name?: string | null;
  proof_text?: string | null;
  proof_at?: string | null;
}

/** Izoh ostida: kadr so'ragan hujjat (sababi), xodim yuklagan asos va rad etish sababi. */
export default function NoteProofInfo({ n }: { n: NoteProofFields }) {
  const requested = !!n.doc_requested_at;
  const rejected = n.review_status === "sababsiz" && !!n.review_comment;
  if (!requested && !rejected) return null;
  return (
    <div className="flex flex-col gap-1.5 mt-2">
      {requested && (
        <div className="px-2.5 py-1.5 text-xs leading-snug" style={{ background: "rgba(255,140,66,0.1)", borderRadius: 8 }}>
          <p className="flex items-center gap-1 font-bold" style={{ color: "#D46A1F" }}>
            <FileQuestion size={13} className="flex-shrink-0" /> Hujjat so&apos;raldi
            {n.doc_requested_by_nomi && <span className="font-normal" style={{ color: "#91929E" }}>· {n.doc_requested_by_nomi}</span>}
          </p>
          {n.doc_request_comment && <p className="mt-0.5" style={{ color: "#3D4557", whiteSpace: "pre-wrap" }}>{n.doc_request_comment}</p>}
        </div>
      )}
      {n.proof_at && (
        <div className="px-2.5 py-1.5 text-xs leading-snug" style={{ background: "rgba(0,165,120,0.08)", borderRadius: 8 }}>
          <p className="flex items-center gap-1 font-bold" style={{ color: "#00A578" }}>
            <FileCheck2 size={13} className="flex-shrink-0" /> Asos
            <span className="font-normal" style={{ color: "#91929E" }}>· {fmtDateTimeUz(n.proof_at)}</span>
          </p>
          {n.proof_text && <p className="mt-0.5" style={{ color: "#3D4557", whiteSpace: "pre-wrap" }}>{n.proof_text}</p>}
          {n.proof_file_name && <NoteFileLink noteId={n.id} name={n.proof_file_name} proof />}
        </div>
      )}
      {rejected && (
        <div className="px-2.5 py-1.5 text-xs leading-snug" style={{ background: "rgba(255,92,92,0.08)", borderRadius: 8 }}>
          <p className="flex items-center gap-1 font-bold" style={{ color: "#E5484D" }}>
            <XCircle size={13} className="flex-shrink-0" /> Rad etish sababi
          </p>
          <p className="mt-0.5" style={{ color: "#3D4557", whiteSpace: "pre-wrap" }}>{n.review_comment}</p>
        </div>
      )}
    </div>
  );
}
