-- Davomat arizasi: rad etish sababi, hujjat so'rash va xodim yuklagan asos.
-- Backend ishga tushganda avtomatik qo'llanadi (main.py); qo'lda ham xavfsiz.
ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS review_comment TEXT;
ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS doc_request_comment TEXT;
ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS doc_requested_by INTEGER REFERENCES employees(id);
ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS doc_requested_at TIMESTAMP;
ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS proof_file_name VARCHAR(255);
ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS proof_file_type VARCHAR(100);
ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS proof_file_b64 TEXT;
ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS proof_text TEXT;
ALTER TABLE attendance_notes ADD COLUMN IF NOT EXISTS proof_at TIMESTAMP;
