import { useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clipboard,
  Download,
  FileCode2,
  Loader2,
  RotateCcw,
  ShieldCheck,
  Wrench
} from "lucide-react";

type RepairResult = {
  language: string;
  detected_language: string;
  language_confidence: number;
  language_detection_reason: string;
  indent_style: string;
  indent_size: number;
  indentation_confidence: number;
  indentation_detection_reason: string;
  original_line_count: number;
  repaired_line_count: number;
  lines_changed: number;
  confidence: number;
  ambiguous_blocks: number;
  warnings: string[];
  summary: string[];
  repaired_code: string;
};

type Example = {
  label: string;
  code: string;
};

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8004";

const examples: Example[] = [
  {
    label: "Broken Python",
    code: 'def hello():\nprint("hi")\nif True:\nprint("yes")'
  },
  {
    label: "Broken JavaScript",
    code: 'function test(){\nconsole.log("hi");\nif(true){\nconsole.log("yes");\n}\n}'
  },
  {
    label: "Broken HTML",
    code: "<main>\n<section>\n<h1>CodeAlign</h1>\n<p>Repair indentation</p>\n</section>\n</main>"
  },
  {
    label: "Valid JSON",
    code: '{"tool":"CodeAlign","languages":["python","javascript","html"],"safe":true}'
  },
  {
    label: "Invalid JSON",
    code: '{"tool":"CodeAlign","safe":true,}'
  }
];

const languageLabels: Record<string, string> = {
  python: "Python",
  javascript: "JavaScript",
  typescript: "TypeScript",
  java: "Java",
  c: "C",
  cpp: "C++",
  csharp: "C#",
  html: "HTML",
  xml: "XML",
  json: "JSON",
  plain: "Plain / Generic"
};

const extensionByLanguage: Record<string, string> = {
  python: "py",
  javascript: "js",
  typescript: "ts",
  java: "java",
  c: "c",
  cpp: "cpp",
  csharp: "cs",
  html: "html",
  xml: "xml",
  json: "json",
  plain: "txt"
};

function isRepairResult(value: unknown): value is RepairResult {
  if (!value || typeof value !== "object") {
    return false;
  }

  const candidate = value as Partial<RepairResult>;
  return (
    typeof candidate.detected_language === "string" &&
    typeof candidate.language_confidence === "number" &&
    typeof candidate.language_detection_reason === "string" &&
    typeof candidate.indent_style === "string" &&
    typeof candidate.indent_size === "number" &&
    typeof candidate.indentation_confidence === "number" &&
    typeof candidate.indentation_detection_reason === "string" &&
    typeof candidate.confidence === "number" &&
    typeof candidate.lines_changed === "number" &&
    typeof candidate.ambiguous_blocks === "number" &&
    Array.isArray(candidate.warnings) &&
    Array.isArray(candidate.summary) &&
    typeof candidate.repaired_code === "string"
  );
}

function apiErrorMessage(payload: unknown): string {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail: unknown }).detail;
    return typeof detail === "string" ? detail : "Repair request failed.";
  }
  return "Repair request failed.";
}

function App() {
  const [code, setCode] = useState("");
  const [lastOriginalCode, setLastOriginalCode] = useState("");
  const [result, setResult] = useState<RepairResult | null>(null);
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [copied, setCopied] = useState(false);

  const inputStats = useMemo(() => {
    const lines = code.length === 0 ? 0 : code.split(/\r\n|\r|\n/).length;
    return { lines, characters: code.length };
  }, [code]);

  const diffRows = useMemo(() => {
    if (!result) {
      return [];
    }

    const before = lastOriginalCode.split(/\r\n|\r|\n/);
    const after = result.repaired_code.split(/\r\n|\r|\n/);
    const length = Math.max(before.length, after.length);
    return Array.from({ length }, (_, index) => {
      const original = before[index] ?? "";
      const repaired = after[index] ?? "";
      return {
        line: index + 1,
        original,
        repaired,
        changed: original !== repaired
      };
    });
  }, [lastOriginalCode, result]);

  const repairIndentation = async () => {
    setError("");
    setCopied(false);

    if (!code.trim()) {
      setError("Code input cannot be empty.");
      return;
    }

    setIsLoading(true);
    try {
      const response = await fetch(`${API_URL}/repair`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code })
      });

      const payload: unknown = await response.json();
      if (!response.ok) {
        throw new Error(apiErrorMessage(payload));
      }

      if (!isRepairResult(payload)) {
        throw new Error("Repair response was incomplete.");
      }

      setLastOriginalCode(code);
      setResult(payload);
    } catch (caught) {
      setResult(null);
      setError(caught instanceof Error ? caught.message : "Repair request failed.");
    } finally {
      setIsLoading(false);
    }
  };

  const updateCode = (value: string) => {
    setCode(value);
    setResult(null);
    setLastOriginalCode("");
    setError("");
    setCopied(false);
  };

  const clearInput = () => {
    setCode("");
    setLastOriginalCode("");
    setResult(null);
    setError("");
    setCopied(false);
  };

  const copyRepairedCode = async () => {
    if (!result) {
      return;
    }
    const copiedToClipboard = await copyTextToClipboard(result.repaired_code);
    if (copiedToClipboard) {
      setError("");
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
      return;
    }
    setCopied(false);
    setError("Unable to copy repaired code in this browser. Select the repaired output and copy it manually.");
  };

  const downloadRepairedCode = () => {
    if (!result) {
      return;
    }
    const extension = extensionByLanguage[result.detected_language] ?? extensionByLanguage[result.language] ?? "txt";
    const blob = new Blob([result.repaired_code], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `codealign-repaired.${extension}`;
    anchor.rel = "noopener";
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  };

  const loadExample = (example: Example) => {
    updateCode(example.code);
  };

  return (
    <main className="min-h-screen bg-neutral-950 text-zinc-100">
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-6 px-4 py-6 sm:px-6 lg:px-8">
        <header className="flex flex-col gap-4 border-b border-zinc-800 pb-6 lg:flex-row lg:items-end lg:justify-between">
          <div className="flex items-center gap-3">
            <div className="grid size-11 place-items-center rounded-lg border border-emerald-400/35 bg-emerald-500/10 text-emerald-200">
              <FileCode2 size={24} aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-3xl font-semibold tracking-normal text-white sm:text-4xl">CodeAlign</h1>
              <p className="mt-1 text-sm font-medium text-zinc-300 sm:text-base">
                Broken Code Indentation Repair Tool
              </p>
            </div>
          </div>
          <div className="flex max-w-xl items-center gap-2 rounded-lg border border-emerald-400/30 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-100">
            <ShieldCheck size={18} className="shrink-0" aria-hidden="true" />
            <span>CodeAlign processes pasted code for repair and does not store it.</span>
          </div>
        </header>

        <section className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(420px,0.82fr)]">
          <div className="rounded-lg border border-zinc-800 bg-zinc-900/80 shadow-panel">
            <div className="border-b border-zinc-800 p-4">
              <div>
                <h2 className="text-base font-semibold text-white">Paste Damaged Code</h2>
                <p className="mt-1 text-sm text-zinc-400">Language and indentation are detected automatically during repair.</p>
              </div>
            </div>

            <div className="flex flex-col gap-3 border-b border-zinc-800 bg-zinc-950/40 px-4 py-3 md:flex-row md:items-center md:justify-between">
              <div className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Automatic repair mode</div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  className="inline-flex h-10 items-center gap-2 rounded-md bg-emerald-400 px-4 text-sm font-semibold text-zinc-950 shadow-sm shadow-emerald-950/30 transition hover:bg-emerald-300 disabled:cursor-not-allowed disabled:bg-zinc-800 disabled:text-zinc-500 disabled:shadow-none"
                  type="button"
                  onClick={repairIndentation}
                  disabled={isLoading || !code.trim()}
                >
                  {isLoading ? <Loader2 size={17} className="animate-spin" aria-hidden="true" /> : <Wrench size={17} aria-hidden="true" />}
                  Repair Indentation
                </button>
                <button
                  className="inline-flex h-10 items-center gap-2 rounded-md border border-zinc-700 px-3 text-sm font-semibold text-zinc-300 transition hover:border-zinc-500 hover:bg-zinc-800 hover:text-zinc-100"
                  type="button"
                  onClick={clearInput}
                >
                  <RotateCcw size={16} aria-hidden="true" />
                  Clear
                </button>
              </div>
            </div>

            <div className="p-4">
              <textarea
                className="min-h-[520px] w-full resize-y rounded-md border border-zinc-800 bg-zinc-950 p-4 font-mono text-sm leading-6 text-zinc-100 outline-none ring-emerald-500/40 transition placeholder:text-zinc-600 focus:ring-2"
                spellCheck={false}
                value={code}
                onChange={(event) => updateCode(event.target.value)}
                placeholder="Paste damaged code here. CodeAlign will detect language and indentation automatically."
              />
              <div className="mt-3 flex flex-wrap items-center justify-between gap-3 text-xs text-zinc-400">
                <span>{inputStats.lines.toLocaleString()} lines</span>
                <span>{inputStats.characters.toLocaleString()} characters</span>
              </div>
              {error ? (
                <div className="mt-4 flex items-start gap-2 rounded-md border border-rose-400/40 bg-rose-500/10 p-3 text-sm text-rose-100">
                  <AlertTriangle size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
                  <span>{error}</span>
                </div>
              ) : null}
            </div>
          </div>

          <div className="flex flex-col gap-6">
            <section className="rounded-lg border border-zinc-800 bg-zinc-900/80 shadow-panel">
              <div className="border-b border-zinc-800 p-4">
                <h2 className="text-base font-semibold text-white">Auto Detection</h2>
              </div>
              {result ? (
                <>
                  <div className="flex flex-wrap gap-2 p-4">
                    <DetectionBadge label="Language" value={languageLabel(result.detected_language)} />
                    <DetectionBadge label="Indentation" value={indentationLabel(result)} />
                    <DetectionBadge
                      label="Language Detection Confidence"
                      value={`${result.language_confidence}%`}
                      tone={result.language_confidence < 70 ? "warning" : "neutral"}
                    />
                    <DetectionBadge
                      label="Indentation Detection Confidence"
                      value={`${result.indentation_confidence}%`}
                      tone={result.indentation_confidence < 70 ? "warning" : "neutral"}
                    />
                  </div>
                  <div className="space-y-2 border-t border-zinc-800 p-4 text-sm">
                    <p className="text-zinc-400">
                      Detection confidence: How sure CodeAlign is about the detected language and indentation style.
                    </p>
                    <p className="text-zinc-300">
                      <span className="font-semibold text-zinc-100">Language:</span> {result.language_detection_reason}
                    </p>
                    <p className="text-zinc-300">
                      <span className="font-semibold text-zinc-100">Indentation:</span> {result.indentation_detection_reason}
                    </p>
                  </div>
                </>
              ) : (
                <div className="p-4 text-sm text-zinc-500">Detection details will appear after repair.</div>
              )}
            </section>

            <section className="rounded-lg border border-zinc-800 bg-zinc-900/80 shadow-panel">
              <div className="flex items-center justify-between gap-3 border-b border-zinc-800 p-4">
                <h2 className="text-base font-semibold text-white">Repaired Code</h2>
                <div className="flex items-center gap-2">
                  <button
                    className="inline-flex size-10 items-center justify-center rounded-md border border-zinc-700 text-zinc-200 transition hover:border-emerald-400 hover:text-emerald-100 disabled:cursor-not-allowed disabled:text-zinc-600"
                    type="button"
                    title="Copy repaired code"
                    onClick={copyRepairedCode}
                    disabled={!result}
                  >
                    {copied ? <CheckCircle2 size={18} className="text-emerald-300" aria-hidden="true" /> : <Clipboard size={18} aria-hidden="true" />}
                  </button>
                  <button
                    className="inline-flex size-10 items-center justify-center rounded-md border border-zinc-700 text-zinc-200 transition hover:border-emerald-400 hover:text-emerald-100 disabled:cursor-not-allowed disabled:text-zinc-600"
                    type="button"
                    title="Download repaired file"
                    onClick={downloadRepairedCode}
                    disabled={!result}
                  >
                    <Download size={18} aria-hidden="true" />
                  </button>
                </div>
              </div>
              {result ? (
                <pre className="min-h-[260px] overflow-auto rounded-b-lg bg-zinc-950 p-4 font-mono text-sm leading-6 text-zinc-100">
                  <code>{result.repaired_code}</code>
                </pre>
              ) : (
                <div className="grid min-h-[260px] place-items-center rounded-b-lg bg-zinc-950 p-6 text-sm text-zinc-500">
                  Repaired code will appear here after running indentation repair.
                </div>
              )}
            </section>

            <section className="rounded-lg border border-zinc-800 bg-zinc-900/80 shadow-panel">
              <div className="border-b border-zinc-800 p-4">
                <h2 className="text-base font-semibold text-white">Repair Summary</h2>
                <p className="mt-1 text-sm text-zinc-400">
                  Repair confidence: How reliable the repaired indentation appears based on ambiguity and repair rules.
                </p>
              </div>
              <div className="grid gap-3 p-4 sm:grid-cols-3">
                <Metric label="Repair Confidence" value={result ? `${result.confidence}%` : "-"} tone={confidenceTone(result?.confidence ?? 0)} />
                <Metric label="Lines Changed" value={result ? String(result.lines_changed) : "-"} />
                <Metric label="Ambiguous Blocks" value={result ? String(result.ambiguous_blocks) : "-"} tone={result?.ambiguous_blocks ? "warning" : "neutral"} />
              </div>
              <div className="space-y-4 border-t border-zinc-800 p-4">
                <SummaryList title="Summary" items={result?.summary ?? []} empty="No repair run yet." />
                <WarningList warnings={result?.warnings ?? []} />
              </div>
            </section>
          </div>
        </section>

        <section className="rounded-lg border border-zinc-800 bg-zinc-900/80 shadow-panel">
          <div className="flex flex-col gap-1 border-b border-zinc-800 p-4 sm:flex-row sm:items-center sm:justify-between">
            <h2 className="text-base font-semibold text-white">Examples</h2>
            <span className="text-xs text-zinc-400">Load an example, then click Repair Indentation.</span>
          </div>
          <div className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-5">
            {examples.map((example) => (
              <button
                key={example.label}
                className="rounded-md border border-zinc-700 bg-zinc-950 px-4 py-3 text-left text-sm font-semibold text-zinc-200 transition hover:border-emerald-400/50 hover:bg-emerald-500/10 hover:text-emerald-100"
                type="button"
                onClick={() => loadExample(example)}
              >
                {example.label}
              </button>
            ))}
          </div>
        </section>

        <section className="rounded-lg border border-zinc-800 bg-zinc-900/80 shadow-panel">
          <div className="flex flex-col gap-1 border-b border-zinc-800 p-4 sm:flex-row sm:items-center sm:justify-between">
            <h2 className="text-base font-semibold text-white">Before / After Diff</h2>
            {result ? (
              <span className="text-xs text-zinc-400">
                {result.original_line_count.toLocaleString()} original lines / {result.repaired_line_count.toLocaleString()} repaired lines
              </span>
            ) : null}
          </div>
          <div className="grid max-h-[560px] overflow-auto lg:grid-cols-2">
            <DiffPane title="Original" rows={diffRows} side="original" />
            <DiffPane title="Repaired" rows={diffRows} side="repaired" />
          </div>
        </section>
      </div>
    </main>
  );
}

function DetectionBadge({
  label,
  value,
  tone = "neutral"
}: {
  label: string;
  value: string;
  tone?: "neutral" | "warning";
}) {
  const toneClass =
    tone === "warning"
      ? "border-amber-400/30 bg-amber-500/10 text-amber-100"
      : "border-zinc-700 bg-zinc-950 text-zinc-100";

  return (
    <div className={`rounded-md border px-3 py-2 ${toneClass}`}>
      <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400">{label}</div>
      <div className="mt-1 text-sm font-semibold">{value}</div>
    </div>
  );
}

function Metric({ label, value, tone = "neutral" }: { label: string; value: string; tone?: "neutral" | "success" | "warning" }) {
  const toneClass =
    tone === "success"
      ? "border-emerald-400/30 bg-emerald-500/10 text-emerald-100"
      : tone === "warning"
        ? "border-amber-400/30 bg-amber-500/10 text-amber-100"
        : "border-zinc-700 bg-zinc-950 text-zinc-100";

  return (
    <div className={`rounded-md border p-3 ${toneClass}`}>
      <div className="text-xs font-semibold uppercase tracking-wide text-zinc-400">{label}</div>
      <div className="mt-2 text-2xl font-semibold">{value}</div>
    </div>
  );
}

function SummaryList({ title, items, empty }: { title: string; items: string[]; empty: string }) {
  return (
    <div>
      <h3 className="mb-2 text-sm font-semibold text-zinc-200">{title}</h3>
      {items.length ? (
        <ul className="space-y-2 text-sm text-zinc-300">
          {items.map((item) => (
            <li key={item} className="flex items-start gap-2">
              <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-emerald-300" aria-hidden="true" />
              <span>{item}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-zinc-500">{empty}</p>
      )}
    </div>
  );
}

function WarningList({ warnings }: { warnings: string[] }) {
  if (!warnings.length) {
    return (
      <div>
        <h3 className="mb-2 text-sm font-semibold text-zinc-200">Warnings</h3>
        <p className="text-sm text-zinc-500">No warnings.</p>
      </div>
    );
  }

  return (
    <div>
      <h3 className="mb-2 text-sm font-semibold text-zinc-200">Warnings</h3>
      <ul className="space-y-2 text-sm text-amber-100">
        {warnings.map((warning) => (
          <li key={warning} className="flex items-start gap-2 rounded-md border border-amber-400/30 bg-amber-500/10 p-2">
            <AlertTriangle size={16} className="mt-0.5 shrink-0 text-amber-300" aria-hidden="true" />
            <span>{warning}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function DiffPane({
  title,
  rows,
  side
}: {
  title: string;
  rows: Array<{ line: number; original: string; repaired: string; changed: boolean }>;
  side: "original" | "repaired";
}) {
  return (
    <div className="min-w-0 border-zinc-800 lg:border-r lg:last:border-r-0">
      <div className="sticky top-0 z-10 border-b border-zinc-800 bg-zinc-900 px-4 py-2 text-xs font-semibold uppercase tracking-wide text-zinc-400">
        {title}
      </div>
      <div className="font-mono text-xs leading-5">
        {rows.length ? (
          rows.map((row) => (
            <div
              key={`${side}-${row.line}`}
              className={`grid grid-cols-[56px_minmax(0,1fr)] border-b border-zinc-900 ${
                row.changed ? "bg-amber-400/10 text-amber-50" : "bg-zinc-950 text-zinc-300"
              }`}
            >
              <span className="select-none border-r border-zinc-800 px-3 py-1 text-right text-zinc-500">{row.line}</span>
              <code className="overflow-x-auto whitespace-pre px-3 py-1">{side === "original" ? row.original : row.repaired}</code>
            </div>
          ))
        ) : (
          <div className="bg-zinc-950 px-4 py-8 text-sm text-zinc-500">No diff yet.</div>
        )}
      </div>
    </div>
  );
}

function languageLabel(language: string): string {
  return languageLabels[language] ?? language;
}

function indentationLabel(result: RepairResult): string {
  return result.indent_style === "tabs" ? "Tabs" : `${result.indent_size} spaces`;
}

async function copyTextToClipboard(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fall through to the textarea-based browser fallback.
  }

  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "true");
  textarea.style.position = "fixed";
  textarea.style.left = "-9999px";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);

  try {
    textarea.focus();
    textarea.select();
    return typeof document.execCommand === "function" && document.execCommand("copy");
  } catch {
    return false;
  } finally {
    textarea.remove();
  }
}

function confidenceTone(confidence: number): "neutral" | "success" | "warning" {
  if (confidence >= 85) {
    return "success";
  }
  if (confidence > 0) {
    return "warning";
  }
  return "neutral";
}

export default App;
