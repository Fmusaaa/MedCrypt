import { FileImage, UploadCloud } from "lucide-react";
import { useId, useRef, useState } from "react";
import { fmtBytes } from "../format";

interface Props {
  accept: string;
  hint: string;
  file: File | null;
  onFile: (file: File) => void;
  multiple?: boolean;
  onFiles?: (files: File[]) => void;
}

export function Dropzone({ accept, hint, file, onFile, multiple = false, onFiles }: Props) {
  const inputId = useId();
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const take = (list: FileList | null) => {
    if (!list || list.length === 0) return;
    if (multiple && onFiles) onFiles(Array.from(list));
    else onFile(list[0]);
  };

  return (
    <div
      onDragOver={(event) => {
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        take(event.dataTransfer.files);
      }}
      className={`relative flex flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition ${
        dragging ? "border-brand-500 bg-brand-50" : "border-slate-300 bg-white hover:border-brand-500"
      }`}
    >
      {file ? (
        <FileImage className="size-10 text-brand-600" aria-hidden />
      ) : (
        <UploadCloud className="size-10 text-slate-400" aria-hidden />
      )}
      <p className="mt-3 text-sm font-semibold text-slate-800">
        {file ? file.name : multiple ? "Seret beberapa citra ke sini" : "Seret citra ke sini"}
      </p>
      <p className="mt-1 text-xs text-slate-500">{file ? fmtBytes(file.size) : hint}</p>
      <label htmlFor={inputId} className="btn btn-secondary mt-4 cursor-pointer">
        {file ? "Ganti berkas" : "Pilih berkas"}
      </label>
      <input
        id={inputId}
        ref={input}
        type="file"
        className="sr-only"
        accept={accept}
        multiple={multiple}
        onChange={(event) => {
          take(event.target.files);
          if (input.current) input.current.value = "";
        }}
      />
    </div>
  );
}
