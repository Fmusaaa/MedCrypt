import type { DecodeResult, EncodeResult, EvaluateResult, Expertise, InspectResult, Meta } from "./types";

export interface FilePayload {
  name: string;
  data_b64: string;
}

export class ApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, { ...init, cache: "no-store", credentials: "same-origin" });
  } catch {
    throw new ApiError("network", "Server MedCrypt tidak dapat dihubungi. Pastikan `python -m web` berjalan.", 0);
  }
  const text = await response.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }
  if (!response.ok) {
    const error = (body as { error?: { code?: string; message?: string } } | null)?.error;
    throw new ApiError(error?.code ?? "http", error?.message ?? `Permintaan gagal (HTTP ${response.status}).`, response.status);
  }
  return body as T;
}

function postJson<T>(path: string, payload: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

/** Read a File into base64 without a data: URL round trip. */
export async function fileToPayload(file: File | Blob, name?: string): Promise<FilePayload> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = "";
  const chunk = 0x8000;
  for (let index = 0; index < bytes.length; index += chunk) {
    binary += String.fromCharCode(...bytes.subarray(index, index + chunk));
  }
  return { name: name ?? (file instanceof File ? file.name : "upload"), data_b64: btoa(binary) };
}

export function base64ToBlob(data: string, mime: string): Blob {
  const binary = atob(data);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
  return new Blob([bytes], { type: mime });
}

export function downloadBlob(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.rel = "noopener";
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const pngSrc = (data: string) => `data:image/png;base64,${data}`;

export const api = {
  meta: () => request<Meta>("/api/meta"),
  sample: async (kind: "png" | "dicom", seed: number): Promise<File> => {
    const response = await fetch(`/api/samples/${kind}?seed=${seed}`, { cache: "no-store" });
    if (!response.ok) throw new ApiError("sample", "Sampel fantom tidak dapat dibuat.", response.status);
    const name = kind === "png" ? `fantom_toraks_${seed}.png` : `fantom_toraks_${seed}.dcm`;
    return new File([await response.blob()], name, { type: kind === "png" ? "image/png" : "application/dicom" });
  },
  inspect: (file: FilePayload) => postJson<InspectResult>("/api/inspect", { file }),
  encode: (file: FilePayload, expertise: Expertise, password: string, maskApproved: boolean) =>
    postJson<EncodeResult>("/api/encode", { file, expertise, password, mask_approved: maskApproved }),
  decode: (file: FilePayload, password: string) => postJson<DecodeResult>("/api/decode", { file, password }),
  evaluate: (body: {
    source: "synthetic" | "files";
    count?: number;
    size?: number;
    seed?: number;
    include_max?: boolean;
    files?: FilePayload[];
  }) => postJson<EvaluateResult>("/api/evaluate", body),
};
