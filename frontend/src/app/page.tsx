
"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  AudioLines,
  Download,
  LoaderCircle,
  CheckCircle2,
  AlertCircle,
  Link2,
  FileText,
  FileCode2,
  FileAudio,
  Clock3,
  Layers3,
  ArrowRight,
  RefreshCw,
} from "lucide-react";

// Em produção, frontend e API ficam no mesmo
// endereço (o Cloudflare Tunnel envia /api e
// /health para o backend), então o padrão é "".
// Em desenvolvimento, o backend roda na porta 8000.
const API_URL =
  process.env.NEXT_PUBLIC_API_URL ??
  (process.env.NODE_ENV === "production"
    ? ""
    : "http://127.0.0.1:8000");

type ExtractionStage =
  | "idle"
  | "running"
  | "completed"
  | "error";

interface ExtractionResult {
  success: boolean;
  title: string;
  total_blocks: number;
  collected_blocks: number;
  missing_blocks: number;
  progress: number;
  files: {
    txt: string;
    md: string;
  };
}

interface ExtractionProgress {
  status: string;
  message: string;
  total_blocks: number;
  collected_blocks: number;
  percentage: number | null;
  result?: ExtractionResult | null;
}

function formatTime(seconds: number) {
  const minutes = Math.floor(seconds / 60);
  const remaining = seconds % 60;

  return `${String(minutes).padStart(2, "0")}:${String(
    remaining
  ).padStart(2, "0")}`;
}

function clampProgress(value: number) {
  return Math.min(100, Math.max(0, value));
}

export default function Home() {
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");

  const [stage, setStage] =
    useState<ExtractionStage>("idle");

  const [error, setError] = useState("");

  const [online, setOnline] =
    useState<boolean | null>(null);

  const [elapsed, setElapsed] = useState(0);

  const [startedAt, setStartedAt] =
    useState<number | null>(null);

  const [result, setResult] =
    useState<ExtractionResult | null>(null);

  const [progress, setProgress] =
    useState<ExtractionProgress | null>(null);

  // Indica que o backend aceitou a extração
  // e o progresso já foi zerado.
  const [accepted, setAccepted] = useState(false);

  const loading = stage === "running";

  // Verificar disponibilidade do backend.

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;

    const controller = new AbortController();

    async function checkHealth() {
      try {
        const response = await fetch(
          `${API_URL}/health`,
          {
            cache: "no-store",
            signal: controller.signal,
          }
        );

        if (active) {
          setOnline(response.ok);
        }
      } catch {
        if (active && !controller.signal.aborted) {
          setOnline(false);
        }
      } finally {
        if (active) {
          timer = setTimeout(checkHealth, 15000);
        }
      }
    }

    void checkHealth();

    return () => {
      active = false;
      controller.abort();
      clearTimeout(timer);
    };
  }, []);

  // Cronômetro.

  useEffect(() => {
    if (!loading || startedAt === null) return;

    const timer = setInterval(() => {
      setElapsed(
        Math.floor((Date.now() - startedAt) / 1000)
      );
    }, 1000);

    return () => clearInterval(timer);
  }, [loading, startedAt]);

  // Progresso em tempo real.

  useEffect(() => {
    if (!loading || !accepted) return;

    let active = true;
    let timer: ReturnType<typeof setTimeout>;

    const controller = new AbortController();

    // Encerrar o acompanhamento com o resultado
    // final informado pelo backend.
    function finish(nextStage: ExtractionStage) {
      active = false;

      if (startedAt !== null) {
        setElapsed(
          Math.floor((Date.now() - startedAt) / 1000)
        );
      }

      setStartedAt(null);
      setStage(nextStage);
    }

    async function fetchProgress() {
      try {
        const response = await fetch(
          `${API_URL}/api/progress`,
          {
            cache: "no-store",
            signal: controller.signal,
          }
        );

        if (response.ok && active) {
          const data: ExtractionProgress =
            await response.json();

          if (!active) return;

          if (data.status === "running") {
            setProgress(data);
          } else if (
            (data.status === "completed" ||
              data.status === "partial") &&
            data.result
          ) {
            setProgress(data);
            setResult(data.result);
            finish("completed");
          } else if (data.status === "error") {
            setError(
              data.message ||
                "Não foi possível realizar a extração."
            );
            finish("error");
          } else if (data.status === "idle") {
            // Backend reiniciado durante a extração.
            setError(
              "A extração foi interrompida. Tente novamente."
            );
            finish("error");
          }
        }
      } catch {
        // Falhas temporárias não interrompem a extração.
      } finally {
        if (active) {
          timer = setTimeout(fetchProgress, 1000);
        }
      }
    }

    void fetchProgress();

    return () => {
      active = false;
      controller.abort();
      clearTimeout(timer);
    };
  }, [loading, accepted, startedAt]);

  // Solicitar extração.

  async function extract(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();

    if (stage !== "idle") return;

    const start = Date.now();

    setError("");
    setResult(null);
    setAccepted(false);
    setElapsed(0);
    setStartedAt(start);

    setProgress({
      status: "running",
      message: "Iniciando extração...",
      total_blocks: 0,
      collected_blocks: 0,
      percentage: null,
    });

    setStage("running");

    try {
      const response = await fetch(
        `${API_URL}/api/meeting/extract`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            url: url.trim(),
            title: title.trim(),
          }),
        }
      );

      if (!response.ok) {
        const data = await response
          .json()
          .catch(() => null);

        throw new Error(
          typeof data?.detail === "string"
            ? data.detail
            : "Não foi possível realizar a extração."
        );
      }

      setAccepted(true);

      // A extração segue em segundo plano; o
      // acompanhamento de progresso recebe o
      // resultado e finaliza a tela.
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Erro inesperado durante a extração."
      );

      setElapsed(
        Math.floor((Date.now() - start) / 1000)
      );

      setStartedAt(null);
      setStage("error");
    }
  }

  // Download dos arquivos.

  function download(filename: string) {
    const link = document.createElement("a");

    link.href =
      `${API_URL}/api/download/` +
      encodeURIComponent(filename);

    link.download = filename;
    link.click();
  }

  // Restaurar formulário.

  function resetForm() {
    if (loading) return;

    setUrl("");
    setTitle("");
    setResult(null);
    setError("");
    setProgress(null);
    setElapsed(0);
    setStartedAt(null);
    setStage("idle");
  }

  return (
    <main className="relative flex min-h-dvh flex-col overflow-x-clip bg-[#09090E] text-zinc-100">

      {/* Iluminação decorativa */}

      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 overflow-hidden"
      >
        <div className="absolute -top-64 left-1/2 h-[550px] w-[550px] -translate-x-1/2 rounded-full bg-violet-600/10 blur-[140px]" />
      </div>

      {/* Cabeçalho */}

      <header className="relative shrink-0 border-b border-white/[0.06] bg-[#09090E]/70 backdrop-blur-xl">

        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-3 sm:px-8">

          <div className="flex items-center gap-3">

            <div className="rounded-xl border border-violet-500/20 bg-violet-500/10 p-2.5">

              <AudioLines
                size={22}
                className="text-violet-400"
              />

            </div>

            <div>

              <h1 className="text-sm font-semibold tracking-tight sm:text-base">
                Transcript Extractor
              </h1>

              <p className="mt-0.5 text-[9px] font-medium tracking-[0.18em] text-zinc-500 sm:text-[10px]">
                GERMANO CONSULTORIA
              </p>

            </div>

          </div>

          {/* Status do backend */}

          <div className="flex items-center gap-2 rounded-full border border-white/[0.08] bg-white/[0.03] px-3 py-1.5">

            <span
              className={`h-2 w-2 rounded-full ${
                online === true
                  ? "bg-emerald-400 shadow-[0_0_10px_#34d399]"
                  : online === false
                    ? "bg-red-400"
                    : "animate-pulse bg-amber-400"
              }`}
            />

            <span className="text-xs text-zinc-400">

              {online === true
                ? "Online"
                : online === false
                  ? "Offline"
                  : "Conectando"}

            </span>

          </div>

        </div>

      </header>

      {/* Conteúdo principal */}

      <section className="relative mx-auto grid w-full max-w-7xl flex-1 grid-cols-1 items-center gap-6 px-6 py-4 lg:grid-cols-2 lg:gap-16 lg:px-12 lg:py-3">

        {/* Coluna esquerda */}

        <div className="min-w-0 text-center lg:pr-8 lg:text-left">

          <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-2xl border border-violet-500/20 bg-violet-500/10 shadow-[0_0_35px_#7c3aed15] lg:mx-0">

            <FileAudio
              size={32}
              className="text-violet-400"
            />

          </div>

          <h2 className="text-4xl font-bold tracking-tight sm:text-5xl xl:text-6xl">

            Suas reuniões,

            <span className="block bg-gradient-to-r from-violet-400 to-indigo-300 bg-clip-text text-transparent">
              em texto.
            </span>

          </h2>

          <p className="mx-auto mt-4 max-w-md text-base leading-relaxed text-zinc-400 lg:mx-0">

            Extraia transcrições do tl;dv de forma
            simples, rápida e organizada.

          </p>

          <div className="mt-5 flex items-center justify-center gap-4 text-xs text-zinc-500 lg:justify-start">

            <span className="flex items-center gap-1.5">
              <FileText size={14} />
              TXT
            </span>

            <span className="h-1 w-1 rounded-full bg-zinc-700" />

            <span className="flex items-center gap-1.5">
              <FileCode2 size={14} />
              Markdown
            </span>

          </div>

        </div>

        {/* Coluna direita: extrator */}

        <div className="mx-auto w-full min-w-0 max-w-xl">

          <div className="rounded-2xl border border-white/[0.08] bg-[#111118]/95 p-5 shadow-2xl">

            {/* ================================= */}
            {/* ESTADO 1: NOVA EXTRAÇÃO           */}
            {/* ================================= */}

            {stage === "idle" && (

              <form
                onSubmit={extract}
                className="space-y-4"
              >

                {/* Cabeçalho */}

                <div className="flex items-center gap-3 border-b border-white/[0.06] pb-4">

                  <div className="rounded-lg bg-violet-500/10 p-2.5">

                    <Link2
                      size={19}
                      className="text-violet-400"
                    />

                  </div>

                  <div>

                    <h3 className="font-semibold">
                      Nova extração
                    </h3>

                    <p className="mt-1 text-xs text-zinc-500">
                      Informe os dados da reunião.
                    </p>

                  </div>

                </div>

                {/* Link */}

                <div className="space-y-2">

                  <label
                    htmlFor="url"
                    className="text-sm font-medium text-zinc-300"
                  >
                    Link da reunião
                  </label>

                  <div className="relative">

                    <Link2
                      size={18}
                      className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-zinc-600"
                    />

                    <input
                      id="url"
                      type="url"
                      required
                      value={url}
                      onChange={(e) =>
                        setUrl(e.target.value)
                      }
                      placeholder="https://tldv.io/app/meetings/..."
                      className="w-full min-w-0 rounded-xl border border-white/10 bg-[#09090E] py-3 pl-11 pr-4 text-sm outline-none transition placeholder:text-zinc-600 focus:border-violet-500/70 focus:ring-2 focus:ring-violet-500/10"
                    />

                  </div>

                </div>

                {/* Nome do arquivo */}

                <div className="space-y-2">

                  <label
                    htmlFor="title"
                    className="text-sm font-medium text-zinc-300"
                  >
                    Nome do arquivo
                  </label>

                  <div className="relative">

                    <FileText
                      size={18}
                      className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-zinc-600"
                    />

                    <input
                      id="title"
                      required
                      maxLength={120}
                      value={title}
                      onChange={(e) =>
                        setTitle(e.target.value)
                      }
                      placeholder="Ex.: DIMESO - Cadastros"
                      className="w-full min-w-0 rounded-xl border border-white/10 bg-[#09090E] py-3 pl-11 pr-4 text-sm outline-none transition placeholder:text-zinc-600 focus:border-violet-500/70 focus:ring-2 focus:ring-violet-500/10"
                    />

                  </div>

                </div>

                {/* Botão */}

                <button
                  type="submit"
                  className="group flex w-full cursor-pointer items-center justify-center gap-3 rounded-xl bg-violet-600 px-5 py-3.5 text-sm font-semibold text-white shadow-[0_4px_24px_#7c3aed25] transition hover:bg-violet-500 active:scale-[0.99]"
                >

                  <AudioLines size={19} />

                  Extrair transcrição

                  <ArrowRight
                    size={17}
                    className="transition-transform group-hover:translate-x-1"
                  />

                </button>

              </form>

            )}

            {/* ================================= */}
            {/* ESTADO 2: EXTRAÇÃO EM ANDAMENTO   */}
            {/* ================================= */}

            {stage === "running" && (

              <div className="space-y-4">

                {/* Cabeçalho */}

                <div className="flex items-center gap-3 border-b border-white/[0.06] pb-3">

                  <div className="rounded-lg bg-violet-500/10 p-2.5">

                    <AudioLines
                      size={19}
                      className="text-violet-400"
                    />

                  </div>

                  <div className="min-w-0 flex-1">

                    <h3 className="font-semibold">
                      Extração em andamento
                    </h3>

                    <p
                      title={title}
                      className="mt-1 truncate text-xs text-zinc-500"
                    >
                      {title}
                    </p>

                  </div>

                </div>

                {/* Status compacto */}

                <div
                  aria-live="polite"
                  className="flex items-center gap-3"
                >

                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-violet-500/20 bg-violet-500/10">

                    <LoaderCircle
                      size={22}
                      className="animate-spin text-violet-400"
                    />

                  </div>

                  <div className="min-w-0 flex-1">

                    <p className="text-sm font-medium text-zinc-200">

                      {progress?.message ||
                        "Preparando extração..."}

                    </p>

                    <p className="mt-1 text-xs text-zinc-500">
                      Processamento em andamento
                    </p>

                  </div>

                </div>

                {/* Barra e porcentagem lado a lado */}

                <div className="flex items-center gap-3">

                  <div
                    role="progressbar"
                    aria-label="Progresso da extração"
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={
                      progress?.percentage != null
                        ? clampProgress(progress.percentage)
                        : undefined
                    }
                    className="h-2.5 min-w-0 flex-1 overflow-hidden rounded-full bg-white/[0.07]"
                  >

                    {progress?.percentage != null ? (

                      <div
                        className="h-full rounded-full bg-gradient-to-r from-violet-600 to-indigo-400 transition-all duration-700"
                        style={{
                          width: `${clampProgress(
                            progress.percentage
                          )}%`,
                        }}
                      />

                    ) : (

                      <div className="h-full w-1/3 animate-pulse rounded-full bg-violet-500" />

                    )}

                  </div>

                  <span className="min-w-[68px] shrink-0 text-right text-lg font-bold tabular-nums text-violet-400">

                    {progress?.percentage != null
                      ? `${clampProgress(
                          progress.percentage
                        ).toFixed(1)}%`
                      : "—"}

                  </span>

                </div>

                {/* Cards compactos */}

                <div className="grid grid-cols-3 gap-2 sm:gap-3">

                  {/* Coletados */}

                  <div className="min-w-0 rounded-xl border border-violet-500/10 bg-violet-500/[0.04] p-3 text-center">

                    <Layers3
                      size={17}
                      className="mx-auto mb-2 text-violet-400"
                    />

                    <p className="text-xl font-semibold tabular-nums text-violet-400 sm:text-2xl">

                      {progress?.collected_blocks ?? 0}

                    </p>

                    <p className="mt-1 text-[10px] text-zinc-500 sm:text-xs">
                      Coletados
                    </p>

                  </div>

                  {/* Total */}

                  <div className="min-w-0 rounded-xl border border-white/[0.05] bg-[#15151D] p-3 text-center">

                    <FileText
                      size={17}
                      className="mx-auto mb-2 text-zinc-500"
                    />

                    <p className="text-xl font-semibold tabular-nums sm:text-2xl">

                      {progress?.total_blocks
                        ? progress.total_blocks
                        : "—"}

                    </p>

                    <p className="mt-1 text-[10px] text-zinc-500 sm:text-xs">
                      Identificados
                    </p>

                  </div>

                  {/* Tempo */}

                  <div className="min-w-0 rounded-xl border border-white/[0.05] bg-[#15151D] p-3 text-center">

                    <Clock3
                      size={17}
                      className="mx-auto mb-2 text-zinc-500"
                    />

                    <p className="text-xl font-semibold tabular-nums sm:text-2xl">

                      {formatTime(elapsed)}

                    </p>

                    <p className="mt-1 text-[10px] text-zinc-500 sm:text-xs">
                      Tempo
                    </p>

                  </div>

                </div>

                {/* Avisos */}

                <div className="space-y-1 text-center">

                  {progress?.percentage != null && (

                    <p className="text-[10px] text-zinc-500">
                      Progresso estimado pelos blocos
                      identificados.
                    </p>

                  )}

                  <p className="text-[11px] text-zinc-500">
                    Não feche esta página durante a extração.
                  </p>

                </div>

              </div>

            )}

            {/* ================================= */}
            {/* ESTADO 3: EXTRAÇÃO CONCLUÍDA      */}
            {/* ================================= */}

            {stage === "completed" && result && (

              <div
                aria-live="polite"
                className="space-y-4"
              >

                {/* Cabeçalho */}

                <div className="flex items-center gap-3 border-b border-white/[0.06] pb-3">

                  <div
                    className={`rounded-lg p-2.5 ${
                      result.success
                        ? "bg-emerald-500/10"
                        : "bg-amber-500/10"
                    }`}
                  >

                    {result.success ? (

                      <CheckCircle2
                        size={19}
                        className="text-emerald-400"
                      />

                    ) : (

                      <AlertCircle
                        size={19}
                        className="text-amber-400"
                      />

                    )}

                  </div>

                  <div className="min-w-0 flex-1">

                    <h3 className="font-semibold">

                      {result.success
                        ? "Extração concluída"
                        : "Extração parcial"}

                    </h3>

                    <p
                      title={result.title}
                      className="mt-1 truncate text-xs text-zinc-500"
                    >

                      {result.title}

                    </p>

                  </div>

                </div>

                {/* Resultado compacto */}

                <div
                  className={`space-y-3 rounded-xl border p-4 ${
                    result.success
                      ? "border-emerald-500/15 bg-emerald-500/[0.04]"
                      : "border-amber-500/15 bg-amber-500/[0.04]"
                  }`}
                >

                  {/* Resumo */}

                  <div className="flex items-center gap-2.5">

                    {result.success ? (

                      <CheckCircle2
                        size={22}
                        className="shrink-0 text-emerald-400"
                      />

                    ) : (

                      <AlertCircle
                        size={22}
                        className="shrink-0 text-amber-400"
                      />

                    )}

                    <p className="text-sm font-medium text-zinc-300">

                      {result.collected_blocks} de{" "}
                      {result.total_blocks} blocos identificados

                    </p>

                  </div>

                  {/* Barra final e percentual */}

                  <div className="flex items-center gap-3">

                    <div
                      role="progressbar"
                      aria-label="Resultado da extração"
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={clampProgress(
                        result.progress
                      )}
                      className="h-2.5 min-w-0 flex-1 overflow-hidden rounded-full bg-white/[0.06]"
                    >

                      <div
                        className={`h-full rounded-full transition-all ${
                          result.success
                            ? "bg-emerald-500"
                            : "bg-amber-500"
                        }`}
                        style={{
                          width: `${clampProgress(
                            result.progress
                          )}%`,
                        }}
                      />

                    </div>

                    <span
                      className={`min-w-[68px] shrink-0 text-right text-lg font-bold tabular-nums ${
                        result.success
                          ? "text-emerald-400"
                          : "text-amber-400"
                      }`}
                    >

                      {result.progress.toFixed(1)}%

                    </span>

                  </div>

                  {/* Tempo de extração */}

                  <div className="flex items-center gap-2 text-xs text-zinc-500">

                    <Clock3 size={14} />

                    Tempo de extração:{" "}

                    <span className="font-medium text-zinc-400">
                      {formatTime(elapsed)}
                    </span>

                  </div>

                  {!result.success && (

                    <p className="text-xs leading-relaxed text-amber-400">

                      A transcrição não foi validada como
                      completa. Blocos faltantes identificados:{" "}
                      {result.missing_blocks}.
                      Os arquivos serão disponibilizados
                      como parciais.

                    </p>

                  )}

                </div>

                {/* Downloads */}

                <div>

                  <p className="mb-2 text-[11px] font-medium uppercase tracking-widest text-zinc-500">
                    Arquivos disponíveis
                  </p>

                  <div className="grid grid-cols-2 gap-3">

                    {/* TXT */}

                    <button
                      type="button"
                      onClick={() =>
                        download(result.files.txt)
                      }
                      className="group flex min-w-0 cursor-pointer items-center gap-3 rounded-xl border border-white/10 bg-white/[0.02] p-3 text-left transition hover:border-violet-500/30 hover:bg-violet-500/[0.04]"
                    >

                      <div className="shrink-0 rounded-lg bg-violet-500/10 p-2">

                        <FileText
                          size={18}
                          className="text-violet-400"
                        />

                      </div>

                      <div className="min-w-0 flex-1">

                        <p className="text-sm font-semibold">
                          .TXT
                        </p>

                        <p className="mt-0.5 text-[10px] text-zinc-500">
                          Texto simples
                        </p>

                      </div>

                      <Download
                        size={15}
                        className="hidden shrink-0 text-zinc-500 group-hover:text-violet-400 sm:block"
                      />

                    </button>

                    {/* Markdown */}

                    <button
                      type="button"
                      onClick={() =>
                        download(result.files.md)
                      }
                      className="group flex min-w-0 cursor-pointer items-center gap-3 rounded-xl border border-white/10 bg-white/[0.02] p-3 text-left transition hover:border-violet-500/30 hover:bg-violet-500/[0.04]"
                    >

                      <div className="shrink-0 rounded-lg bg-violet-500/10 p-2">

                        <FileCode2
                          size={18}
                          className="text-violet-400"
                        />

                      </div>

                      <div className="min-w-0 flex-1">

                        <p className="text-sm font-semibold">
                          .MD
                        </p>

                        <p className="mt-0.5 text-[10px] text-zinc-500">
                          Markdown
                        </p>

                      </div>

                      <Download
                        size={15}
                        className="hidden shrink-0 text-zinc-500 group-hover:text-violet-400 sm:block"
                      />

                    </button>

                  </div>

                </div>

                {/* Nova extração */}

                <button
                  type="button"
                  onClick={resetForm}
                  className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl border border-violet-500/20 bg-violet-500/[0.06] px-4 py-2.5 text-sm font-medium text-violet-400 transition hover:border-violet-500/40 hover:bg-violet-500/10"
                >

                  <RefreshCw size={16} />

                  Nova extração

                </button>

              </div>

            )}

            {/* ================================= */}
            {/* ESTADO 4: ERRO NA EXTRAÇÃO         */}
            {/* ================================= */}

            {stage === "error" && (

              <div className="space-y-4">

                <div className="flex items-center gap-3 border-b border-white/[0.06] pb-3">

                  <div className="rounded-lg bg-red-500/10 p-2.5">

                    <AlertCircle
                      size={19}
                      className="text-red-400"
                    />

                  </div>

                  <div>

                    <h3 className="font-semibold">
                      Falha na extração
                    </h3>

                    <p className="mt-1 text-xs text-zinc-500">
                      Não foi possível concluir a operação.
                    </p>

                  </div>

                </div>

                <div
                  role="alert"
                  className="space-y-3 rounded-xl border border-red-500/15 bg-red-500/[0.04] p-4"
                >

                  <div className="flex items-center gap-2.5">

                    <AlertCircle
                      size={22}
                      className="shrink-0 text-red-400"
                    />

                    <p className="text-sm font-semibold text-red-400">
                      Não foi possível extrair
                    </p>

                  </div>

                  <p className="break-words text-sm leading-relaxed text-zinc-400">

                    {error}

                  </p>

                  <div className="flex items-center gap-2 text-xs text-zinc-500">

                    <Clock3 size={14} />

                    Tempo decorrido:{" "}
                    {formatTime(elapsed)}

                  </div>

                </div>

                <button
                  type="button"
                  onClick={resetForm}
                  className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl border border-violet-500/20 bg-violet-500/[0.06] px-4 py-2.5 text-sm font-medium text-violet-400 transition hover:border-violet-500/40 hover:bg-violet-500/10"
                >

                  <RefreshCw size={16} />

                  Nova extração

                </button>

              </div>

            )}

          </div>

        </div>

      </section>

      {/* Rodapé */}

      <footer className="relative shrink-0 border-t border-white/[0.06] px-6 py-2.5 text-center">

        <p className="text-xs text-zinc-500">

          Transcript Extractor · v1.5

          <span className="mx-2 text-zinc-700">
            |
          </span>

          Germano Consultoria

        </p>

      </footer>

    </main>
  );
}
