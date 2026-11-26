import type { Expertise } from "../types";

export const EMPTY_EXPERTISE: Expertise = {
  patient_name: "",
  birth_date: "",
  sex: "",
  medical_record_number: "",
  accession_number: "",
  modality: "DX",
  projection: "PA",
  position: "ERECT",
  kv: "",
  mas: "",
  clinical_info: "",
  description: "",
  impression: "",
  icd10: "",
};

export const FIELD_LABELS: Record<keyof Expertise, string> = {
  patient_name: "Nama pasien",
  birth_date: "Tanggal lahir",
  sex: "Jenis kelamin",
  medical_record_number: "No. rekam medis",
  accession_number: "Accession Number",
  modality: "Modalitas",
  projection: "Proyeksi",
  position: "Posisi",
  kv: "kV",
  mas: "mAs",
  clinical_info: "Klinis",
  description: "Deskripsi",
  impression: "Kesan",
  icd10: "ICD-10",
};

export const SEX_LABELS: Record<string, string> = { "": "Tidak diisi", L: "Laki-laki", P: "Perempuan" };
const PROJECTION_LABELS: Record<string, string> = { PA: "PA", AP: "AP", LATERAL: "Lateral", RLD: "RLD (right lateral decubitus)" };
const POSITION_LABELS: Record<string, string> = { ERECT: "Erect", SUPINE: "Supine", DECUBITUS: "Decubitus" };
const MODALITY_LABELS: Record<string, string> = { DX: "DX — radiografi digital", CR: "CR — computed radiography", CT: "CT" };

function Text({
  id,
  label,
  value,
  onChange,
  placeholder,
  required = false,
}: {
  id: keyof Expertise;
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  required?: boolean;
}) {
  return (
    <div>
      <label htmlFor={id} className="field-label">
        {label}
        {required && <span className="text-rose-600"> *</span>}
      </label>
      <input id={id} className="field" value={value} placeholder={placeholder} required={required} onChange={(event) => onChange(event.target.value)} />
    </div>
  );
}

function Select({
  id,
  label,
  value,
  options,
  labels,
  onChange,
}: {
  id: keyof Expertise;
  label: string;
  value: string;
  options: string[];
  labels: Record<string, string>;
  onChange: (value: string) => void;
}) {
  return (
    <div>
      <label htmlFor={id} className="field-label">
        {label}
      </label>
      <select id={id} className="field" value={value} onChange={(event) => onChange(event.target.value)}>
        {options.map((option) => (
          <option key={option} value={option}>
            {labels[option] ?? option}
          </option>
        ))}
      </select>
    </div>
  );
}

function Area({
  id,
  label,
  value,
  onChange,
  placeholder,
  rows = 3,
}: {
  id: keyof Expertise;
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  rows?: number;
}) {
  return (
    <div>
      <label htmlFor={id} className="field-label">
        {label}
      </label>
      <textarea id={id} rows={rows} className="field resize-y" value={value} placeholder={placeholder} onChange={(event) => onChange(event.target.value)} />
    </div>
  );
}

export function ExpertiseForm({ value, onChange }: { value: Expertise; onChange: (value: Expertise) => void }) {
  const set = (field: keyof Expertise) => (next: string) => onChange({ ...value, [field]: next });
  const text = (field: keyof Expertise) => String(value[field] ?? "");

  return (
    <div className="space-y-6">
      <fieldset>
        <legend className="mb-3 text-sm font-semibold text-slate-900">Identitas (sintetis atau ter-de-identifikasi)</legend>
        <div className="grid gap-4 sm:grid-cols-3">
          <Text id="patient_name" label="Nama pasien" value={text("patient_name")} onChange={set("patient_name")} placeholder="Pasien Sintetis 01" required />
          <Text id="medical_record_number" label="No. rekam medis" value={text("medical_record_number")} onChange={set("medical_record_number")} placeholder="RM-000123" required />
          <Text id="accession_number" label="Accession Number" value={text("accession_number")} onChange={set("accession_number")} placeholder="ACC-2026-0001" />
          <Text id="birth_date" label="Tanggal lahir (YYYY-MM-DD)" value={text("birth_date")} onChange={set("birth_date")} placeholder="1980-01-31" />
          <Select id="sex" label="Jenis kelamin" value={text("sex")} options={["", "L", "P"]} labels={SEX_LABELS} onChange={set("sex")} />
        </div>
      </fieldset>

      <fieldset>
        <legend className="mb-3 text-sm font-semibold text-slate-900">Pemeriksaan</legend>
        <div className="grid gap-4 sm:grid-cols-3">
          <Select id="modality" label="Modalitas" value={text("modality")} options={["DX", "CR", "CT"]} labels={MODALITY_LABELS} onChange={set("modality")} />
          <Select id="projection" label="Proyeksi" value={text("projection")} options={["PA", "AP", "LATERAL", "RLD"]} labels={PROJECTION_LABELS} onChange={set("projection")} />
          <Select id="position" label="Posisi" value={text("position")} options={["ERECT", "SUPINE", "DECUBITUS"]} labels={POSITION_LABELS} onChange={set("position")} />
          <Text id="kv" label="kV" value={text("kv")} onChange={set("kv")} placeholder="120" />
          <Text id="mas" label="mAs" value={text("mas")} onChange={set("mas")} placeholder="3.2" />
          <Text id="icd10" label="ICD-10" value={text("icd10")} onChange={set("icd10")} placeholder="R91" />
        </div>
      </fieldset>

      <fieldset className="space-y-4">
        <legend className="mb-3 text-sm font-semibold text-slate-900">Ekspertise</legend>
        <Area id="clinical_info" label="Klinis" rows={2} value={text("clinical_info")} onChange={set("clinical_info")} placeholder="Batuk kronis, curiga massa paru." />
        <Area
          id="description"
          label="Deskripsi"
          rows={4}
          value={text("description")}
          onChange={set("description")}
          placeholder="Cor tidak membesar. Tampak opasitas radioopak bulat berbatas tegas di lapangan tengah paru kanan…"
        />
        <Area id="impression" label="Kesan" rows={2} value={text("impression")} onChange={set("impression")} placeholder="Nodul paru kanan, saran CT toraks." />
      </fieldset>
    </div>
  );
}
