import { useState } from "react";
import { pngSrc } from "../api";

export interface ViewerImage {
  key: string;
  label: string;
  png: string;
  caption: string;
}

/** Tabs between previews plus a swipe comparison of the first two images. */
export function ImageViewer({ images, swipe = true }: { images: ViewerImage[]; swipe?: boolean }) {
  const [active, setActive] = useState(images[0]?.key);
  const [mode, setMode] = useState<"single" | "swipe">("single");
  const [split, setSplit] = useState(50);
  const current = images.find((image) => image.key === active) ?? images[0];
  const [left, right] = images;

  return (
    <div className="card overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-3 py-2">
        <div role="tablist" className="flex flex-wrap gap-1">
          {images.map((image) => (
            <button
              key={image.key}
              role="tab"
              aria-selected={mode === "single" && image.key === current.key}
              onClick={() => {
                setMode("single");
                setActive(image.key);
              }}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                mode === "single" && image.key === current.key ? "bg-white text-brand-800 shadow-sm" : "text-slate-600 hover:bg-white"
              }`}
            >
              {image.label}
            </button>
          ))}
          {swipe && right && (
            <button
              role="tab"
              aria-selected={mode === "swipe"}
              onClick={() => setMode("swipe")}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                mode === "swipe" ? "bg-white text-brand-800 shadow-sm" : "text-slate-600 hover:bg-white"
              }`}
            >
              Geser: {left.label} ↔ {right.label}
            </button>
          )}
        </div>
      </div>
      <div className="flex justify-center bg-slate-900 p-3">
        {mode === "single" ? (
          <img src={pngSrc(current.png)} alt={current.caption} className="pixelated max-h-[560px] w-auto max-w-full" />
        ) : (
          <div className="relative inline-block max-h-[560px] select-none">
            <img src={pngSrc(right.png)} alt={right.caption} className="pixelated block max-h-[560px] w-auto max-w-full" />
            <img
              src={pngSrc(left.png)}
              alt={left.caption}
              className="pixelated absolute inset-0 h-full w-full"
              style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }}
            />
            <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-white/90" style={{ left: `${split}%` }} />
            <span className="absolute left-2 top-2 rounded bg-black/60 px-2 py-0.5 text-[11px] font-medium text-white">{left.label}</span>
            <span className="absolute right-2 top-2 rounded bg-black/60 px-2 py-0.5 text-[11px] font-medium text-white">{right.label}</span>
          </div>
        )}
      </div>
      <div className="border-t border-slate-200 px-4 py-3">
        {mode === "swipe" ? (
          <label className="flex items-center gap-3 text-xs text-slate-600">
            <span className="shrink-0">Posisi geser</span>
            <input
              type="range"
              min={0}
              max={100}
              value={split}
              onChange={(event) => setSplit(Number(event.target.value))}
              className="w-full accent-brand-700"
              aria-label="Posisi geser perbandingan"
            />
          </label>
        ) : (
          <p className="text-xs text-slate-600">{current.caption}</p>
        )}
      </div>
    </div>
  );
}
