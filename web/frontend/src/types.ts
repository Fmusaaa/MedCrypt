export interface Meta {
  protocol_version: number;
  header_bytes: number;
  header_bits: number;
  min_password_chars: number;
  max_file_bytes: number;
  max_image_pixels: number;
  kdf_profile: string;
  choices: { modality: string[]; projection: string[]; position: string[]; sex: string[] };
  configurations: Record<string, string>;
  identity_tags: string[];
}

export interface ImageInfo {
  width: number;
  height: number;
  pixels: number;
  bits_allocated: number;
  bits_stored: number;
  photometric: string;
  source_format: string;
  converted_to_grayscale: boolean;
  is_dicom: boolean;
}

export interface MaskInfo {
  roi_coverage_percent: number;
  roni_percent: number;
  roni_pixels: number;
  marker_pixels: number;
  body_threshold: number;
  background_threshold: number;
  margin_px: number;
}

export interface InspectResult {
  image: ImageInfo;
  mask: MaskInfo;
  capacity_bytes: number;
  max_plaintext_bytes: number;
  preview_png: string;
  overlay_png: string;
  form_defaults: Partial<Record<keyof Expertise, string>>;
  identity_tags_found: string[];
}

export interface Expertise {
  patient_name: string;
  birth_date: string;
  sex: string;
  medical_record_number: string;
  accession_number: string;
  modality: string;
  projection: string;
  position: string;
  kv: string | number | null;
  mas: string | number | null;
  clinical_info: string;
  description: string;
  impression: string;
  icd10: string;
}

export interface EncodeMetrics {
  mse: number;
  psnr_db: number | null;
  ssim: number;
  roi_mse: number;
  roi_pixels_changed: number;
  non_roni_pixels_changed: number;
  pixels_changed: number;
  roi_coverage_percent: number;
  roni_percent: number;
  roni_pixels: number;
  body_bytes: number;
  body_capacity_bytes: number;
  embedding_rate_percent: number;
  bpp: number;
  processing_seconds: number;
  kdf_seconds: number;
  chi2_p_cover: number;
  chi2_p_stego: number;
  chi2_prefix_cover: number;
  chi2_prefix_stego: number;
  rs_rate_cover: number;
  rs_rate_stego: number;
  cover_file_bytes: number;
  stego_file_bytes: number;
  document_bytes: number;
}

export interface EncodeResult {
  file: { name: string; mime: string; data_b64: string };
  deidentified: boolean;
  identity_tags_moved: string[];
  metrics: EncodeMetrics;
  mask: MaskInfo;
  images: { original_png: string; stego_png: string; difference_png: string; overlay_png: string };
}

export interface DecodeResult {
  expertise: Expertise;
  dicom_identity: Record<string, string>;
  created_at: string;
  body_bytes: number;
  kdf_seconds: number;
  processing_seconds: number;
  mask: MaskInfo;
}

export interface AcceptanceCheck {
  rq: string;
  criterion: string;
  status: "pass" | "fail" | "not_evaluated";
  measured: string;
}

export type SummaryRow = Record<string, string | number | null> & { config: string; payload_label: string };

export interface TamperRow {
  image_id: string;
  attack: string;
  category: "manipulation" | "fragility";
  rejected: boolean;
  detail: string;
}

export interface EvaluateResult {
  acceptance: AcceptanceCheck[];
  summary: SummaryRow[];
  tamper: TamperRow[];
  manifest: Record<string, unknown> & { dataset: string; seed: number; image_count: number; kdf_profile: string };
  csv: { results: string; summary: string; tamper: string; manifest: string };
}
