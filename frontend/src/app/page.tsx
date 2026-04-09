"use client";

import { useState, useCallback, useRef, useEffect } from "react";
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, Cell,
} from "recharts";

// ── Types ─────────────────────────────────────────────────────────────────────

interface AttackResult {
  attack_name: string;
  attack_description: string;
  transformed_image_b64: string;
  watermark_detected: boolean;
  decoded_data: Record<string, string> | null;
  survived: boolean;
  error: string | null;
}

interface RobustnessResponse {
  original_image_b64: string;
  watermarked_image_b64: string;
  watermark_payload: Record<string, string>;
  results: AttackResult[];
  attacks_survived: number;
  total_attacks: number;
  robustness_score: number;
  summary: string;
}

// ── ScoreDial ─────────────────────────────────────────────────────────────────

function ScoreDial({ score }: { score: number }) {
  const color = score >= 75 ? "#22c55e" : score >= 50 ? "#f59e0b" : "#ef4444";
  return (
    <div className="flex flex-col items-center gap-2">
      <div
        className="w-36 h-36 rounded-full border-4 flex items-center justify-center"
        style={{ borderColor: color, boxShadow: `0 0 32px ${color}44` }}
      >
        <div className="text-center">
          <span className="font-mono font-bold text-4xl" style={{ color }}>{score}</span>
          <span className="font-mono text-lg" style={{ color: "#9ca3af" }}>%</span>
        </div>
      </div>
      <span className="font-mono text-xs" style={{ color: "#9ca3af" }}>ROBUSTNESS SCORE</span>
    </div>
  );
}

// ── AttackCard ────────────────────────────────────────────────────────────────

function AttackCard({ result, index }: { result: AttackResult; index: number }) {
  const [showImg, setShowImg] = useState(false);

  return (
    <div
      className="attack-card bg-white border-2 border-ink rounded-sm overflow-hidden"
      style={{ animationDelay: `${index * 60}ms` }}
    >
      {/* Header */}
      <div
        className="flex items-center justify-between px-4 py-3 border-b-2 border-ink"
        style={{ background: result.survived ? "#f0fdf4" : "#fff1f2" }}
      >
        <span className="font-mono font-bold text-sm">{result.attack_name}</span>
        {result.survived ? (
          <span className="font-mono text-xs font-bold text-green-700 bg-green-100 px-2 py-0.5 rounded-sm border border-green-300">
            ✓ SURVIVED
          </span>
        ) : (
          <span className="font-mono text-xs font-bold text-red-700 bg-red-100 px-2 py-0.5 rounded-sm border border-red-300">
            ✗ DEFEATED
          </span>
        )}
      </div>

      {/* Body */}
      <div className="p-4 space-y-3">
        <p className="text-xs text-ink/60 leading-relaxed">{result.attack_description}</p>

        {result.decoded_data && (
          <div className="bg-ink/5 rounded-sm p-2 font-mono text-xs">
            <div className="text-ink/40 text-[10px] uppercase tracking-wider mb-1">Decoded payload</div>
            {Object.entries(result.decoded_data).map(([k, v]) => (
              <div key={k}>
                <span className="text-steg">{k}</span>: {v}
              </div>
            ))}
          </div>
        )}

        {result.error && (
          <div className="bg-red-50 rounded-sm p-2 font-mono text-xs text-red-600">
            {result.error}
          </div>
        )}

        <button
          onClick={() => setShowImg(!showImg)}
          className="text-xs font-mono text-ink/40 hover:text-steg transition-colors"
        >
          {showImg ? "▲ hide image" : "▼ show attacked image"}
        </button>

        {showImg && (
          <img
            src={`data:image/png;base64,${result.transformed_image_b64}`}
            alt={`After ${result.attack_name}`}
            className="w-full rounded-sm border border-ink/10 object-cover"
            style={{ maxHeight: 180 }}
          />
        )}
      </div>
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────

export default function Home() {
  const [creditInfo, setCreditInfo] = useState<{
    used: number; remaining: number; limit: number;
    credits_per_run: number; runs_remaining: number; safe: boolean;
  } | null>(null);
  const [file,       setFile]       = useState<File | null>(null);
  const [preview,    setPreview]    = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [loading,    setLoading]    = useState(false);
  const [step,       setStep]       = useState("");
  const [result,     setResult]     = useState<RobustnessResponse | null>(null);
  const [error,      setError]      = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const api = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
    fetch(`${api}/api/credits`)
      .then(r => r.json())
      .then(setCreditInfo)
      .catch(() => setCreditInfo(null));
  }, []);

  const handleFile = (f: File) => {
    setFile(f);
    setResult(null);
    setError(null);
    const reader = new FileReader();
    reader.onload = (e) => setPreview(e.target?.result as string);
    reader.readAsDataURL(f);
  };

  const onDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    const f = e.dataTransfer.files[0];
    if (f && f.type.startsWith("image/")) handleFile(f);
  }, []);

  const runTest = async () => {
    if (!file) return;
    setLoading(true);
    setError(null);
    setResult(null);

    try {
      setStep("Uploading and watermarking via Steg.AI...");
      const form = new FormData();
      form.append("file", file);

      const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
      const res = await fetch(`${apiUrl}/api/test-robustness`, {
        method: "POST",
        body: form,
      });

      setStep("Running 8 attacks and decoding...");

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Unknown error" }));
        throw new Error(err.detail || "Request failed");
      }

      const data: RobustnessResponse = await res.json();
      setResult(data);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setLoading(false);
      setStep("");
    }
  };

  const chartData = result?.results.map((r) => ({
    name:     r.attack_name.split(" ")[0],
    survived: r.survived ? 1 : 0,
    color:    r.survived ? "#22c55e" : "#ef4444",
  }));

  return (
    <main className="min-h-screen bg-paper">

      {/* Header */}
      <header className="border-b-2 border-ink bg-ink text-paper px-8 py-5 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <span className="font-mono font-bold text-steg text-xl tracking-tight">STEG.AI</span>
          <div className="w-px h-5 bg-paper/20" />
          <span className="font-mono text-sm text-paper/60 uppercase tracking-wider">Watermark Robustness Tester</span>
        </div>
        <div className="flex items-center gap-4">
          {creditInfo && (
            <span className={`font-mono text-xs ${
              !creditInfo.safe            ? "text-red-400 font-bold" :
              creditInfo.remaining < 20   ? "text-amber-400" :
                                             "text-paper/40"
            }`}>
              {!creditInfo.safe ? "⛔" : creditInfo.remaining < 20 ? "⚠" : ""}
              {" "}{creditInfo.remaining} credits · {creditInfo.runs_remaining} run{creditInfo.runs_remaining !== 1 ? "s" : ""} remaining
            </span>
          )}
          <span className="font-mono text-xs text-paper/30">Built by Noah Merhai</span>
        </div>
      </header>

      <div className="max-w-6xl mx-auto px-6 py-12 space-y-12">

        {/* Hero */}
        <div className="space-y-3">
          <h1 className="font-sans font-bold text-4xl text-ink leading-tight">
            Does your watermark<br />
            <span className="text-steg">survive in the wild?</span>
          </h1>
          <p className="text-ink/60 text-lg max-w-2xl">
            Upload any image. We embed an invisible forensic watermark via the Steg.AI API, run 8
            real-world attacks, and test whether the watermark survives each one.
          </p>
        </div>

        {/* Upload + Attacks legend */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-8">

          {/* Upload */}
          <div>
            <div
              className={`drop-zone relative border-2 border-dashed border-ink rounded-sm p-10 text-center cursor-pointer overflow-hidden ${isDragging ? "over" : ""}`}
              onDragOver={(e) => { e.preventDefault(); setIsDragging(true); }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={onDrop}
              onClick={() => inputRef.current?.click()}
            >
              <input
                ref={inputRef}
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="hidden"
                onChange={(e) => e.target.files?.[0] && handleFile(e.target.files[0])}
              />
              {preview ? (
                <img src={preview} alt="preview" className="mx-auto max-h-48 object-contain rounded-sm" />
              ) : (
                <div className="space-y-3">
                  <div className="text-5xl">⬆</div>
                  <div className="font-mono text-sm text-ink/50">drag & drop or click to upload</div>
                  <div className="font-mono text-xs text-ink/30">PNG · JPEG · WEBP · max 10MB</div>
                </div>
              )}
              {isDragging && <div className="scan-line" />}
            </div>

            {file && (
              <div className="mt-2 font-mono text-xs text-ink/40 flex justify-between">
                <span>{file.name}</span>
                <span>{(file.size / 1024).toFixed(0)} KB</span>
              </div>
            )}

            {creditInfo && !creditInfo.safe && (
              <div className="mb-3 p-3 bg-red-50 border-2 border-red-400 rounded-sm font-mono text-xs text-red-700">
                ⛔ {creditInfo.remaining} credits left — {creditInfo.credits_per_run} needed. Runs blocked.
              </div>
            )}
            {creditInfo && creditInfo.safe && creditInfo.runs_remaining === 1 && (
              <div className="mb-3 p-3 bg-amber-50 border-2 border-amber-400 rounded-sm font-mono text-xs text-amber-700">
                ⚠ Last run available — {creditInfo.remaining} credits remaining.
              </div>
            )}
            <button
              onClick={runTest}
              disabled={!file || loading || (creditInfo !== null && !creditInfo.safe)}
              className="mt-4 w-full py-4 bg-steg text-paper font-mono font-bold text-sm tracking-wider uppercase rounded-sm border-2 border-ink hover:bg-ink transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {loading ? (
                <span className="flex items-center justify-center gap-3">
                  <span className="w-3 h-3 border-2 border-paper border-t-transparent rounded-full animate-spin" />
                  {step || "Running..."}
                </span>
              ) : "Run Robustness Test →"}
            </button>

            {file && !loading && (
              <p className="mt-2 font-mono text-xs text-ink/30 text-center">
                AI attacks 9–13 use HuggingFace hosted models — adds ~3–5 min to total run time
              </p>
            )}
          </div>

          {/* Attacks legend */}
          <div className="border-2 border-ink rounded-sm bg-white p-6">
            <div className="font-mono text-xs text-ink/40 uppercase tracking-wider mb-4">13 Attacks Performed</div>
            {[
              ["JPEG Compression",   "Re-encode at quality 30",                        ""],
              ["Resize 50%",         "Downscale + upscale",                            ""],
              ["Center Crop",        "Remove 10% each edge",                           ""],
              ["Gaussian Blur",      "σ=2 smoothing filter",                           ""],
              ["Color Grade",        "Brightness + contrast + saturation",             ""],
              ["Screenshot Sim",     "Noise + JPEG Q75",                               ""],
              ["Horizontal Flip",    "Mirror image",                                   ""],
              ["Text Overlay",       "Banner + caption overlay",                       ""],
              ["AI Style Transfer",  "HuggingFace img2img strength 0.4 · survive",    "text-steg"],
              ["AI Upscaling",       "HuggingFace 4x super-resolution · survive",     "text-steg"],
              ["AI Inpainting",      "Center 30% ellipse inpainted · survive",        "text-steg"],
              ["AI Img2Img",         "Full redraw at strength 0.85 · fail",           "text-red-500"],
              ["Simulated Deepfake", "Face replaced via SD inpainting · fail",        "text-red-500"],
            ].map(([name, desc, color], i) => (
              <div key={i} className="flex items-start gap-3 mb-3">
                <span className="font-mono text-xs text-ink/30 w-5 mt-0.5">{i + 1}.</span>
                <div>
                  <div className={`font-mono text-sm font-medium ${color}`}>{name}</div>
                  <div className="font-mono text-xs text-ink/40">{desc}</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Error */}
        {error && (
          <div className="border-2 border-red-400 bg-red-50 rounded-sm p-5 font-mono text-sm text-red-700">
            <span className="font-bold">Error: </span>{error}
          </div>
        )}

        {/* Results */}
        {result && (
          <div className="space-y-8">

            {/* Score + summary */}
            <div className="border-2 border-ink rounded-sm bg-white overflow-hidden">
              <div className="bg-ink text-paper px-6 py-3 font-mono text-xs uppercase tracking-wider">
                Results
              </div>
              <div className="p-8 flex flex-col md:flex-row items-center gap-10">
                <ScoreDial score={result.robustness_score} />

                <div className="flex-1 space-y-3">
                  <div className="font-sans text-xl font-bold">
                    {result.attacks_survived}/{result.total_attacks} attacks survived
                  </div>
                  <p className="text-ink/60">{result.summary}</p>
                  <div className="h-24 mt-4">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={chartData} barSize={20}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                        <XAxis dataKey="name" tick={{ fontSize: 9, fontFamily: "JetBrains Mono" }} />
                        <YAxis hide domain={[0, 1]} />
                        <Tooltip
                          formatter={(v) => [v === 1 ? "Survived ✓" : "Defeated ✗", ""]}
                          contentStyle={{ fontFamily: "JetBrains Mono", fontSize: 11 }}
                        />
                        <Bar dataKey="survived" radius={[2, 2, 0, 0]}>
                          {chartData?.map((d, i) => <Cell key={i} fill={d.color} />)}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="text-center space-y-2">
                  <div className="font-mono text-xs text-ink/40 uppercase tracking-wider">Watermarked</div>
                  <img
                    src={`data:image/png;base64,${result.watermarked_image_b64}`}
                    alt="Watermarked"
                    className="w-32 h-32 object-cover border-2 border-ink rounded-sm"
                  />
                  <div className="font-mono text-[10px] text-ink/30">Visually identical ↑</div>
                </div>
              </div>
            </div>

            {/* Payload */}
            <div className="border-2 border-ink rounded-sm bg-white overflow-hidden">
              <div className="bg-ink text-paper px-6 py-3 font-mono text-xs uppercase tracking-wider">
                Embedded Payload
              </div>
              <div className="p-5 font-mono text-sm space-y-1">
                {Object.entries(result.watermark_payload).map(([k, v]) => (
                  <div key={k} className="flex gap-4">
                    <span className="text-steg w-28 shrink-0">{k}</span>
                    <span className="text-ink/70">{v}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Attack cards */}
            <div>
              <div className="font-mono text-xs text-ink/40 uppercase tracking-wider mb-4">
                Attack Breakdown
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                {result.results.map((r, i) => (
                  <AttackCard key={i} result={r} index={i} />
                ))}
              </div>
            </div>

          </div>
        )}
      </div>

      {/* Footer */}
      <footer className="border-t-2 border-ink mt-20 px-8 py-5 flex justify-between font-mono text-xs text-ink/30">
        <span>Built with Steg.AI API v1.0.0 · FastAPI · Next.js</span>
        <span>Noah Merhai — 2026</span>
      </footer>

    </main>
  );
}
