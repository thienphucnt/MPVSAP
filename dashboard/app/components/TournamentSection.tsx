"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Eye,
  MessageSquare,
  Sparkles,
  ThumbsUp,
  Video,
  Youtube,
} from "lucide-react";
import { RunEntry, getCategoryBadgeColor, getStatusBadgeStyle } from "../types";

export function TournamentSection({
  run,
  dayRuns,
  onSelectRun,
}: {
  run: RunEntry;
  dayRuns: RunEntry[];
  onSelectRun: (id: string) => void;
}) {
  const [showErrorTrace, setShowErrorTrace] = useState<boolean>(false);
  if (!run) return null;

  return (
    <div className="space-y-6">
      {dayRuns.length > 1 && (
        <div className="flex flex-wrap items-center gap-2 bg-[#0b0f19] p-3 rounded-xl border border-[#1f2d4d]">
          <span className="text-xs font-bold text-gray-400 uppercase mr-2">
            Select Shorts Run ({dayRuns.length} Runs Today):
          </span>
          {dayRuns.map((r) => {
            const isSelected = r.id === run.id;
            return (
              <button
                key={r.id}
                onClick={() => onSelectRun(r.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold font-mono transition-all flex items-center gap-2 ${
                  isSelected
                    ? "bg-[#00E5FF] text-black ring-2 ring-white"
                    : "bg-[#131b2e] text-gray-300 border border-[#1f2d4d] hover:text-white"
                }`}
              >
                <Video className="w-3.5 h-3.5" />
                <span>GitHub Run #{r.github_run_number}</span>
                <span className={`px-1.5 py-0.2 rounded text-[9px] border ${getStatusBadgeStyle(r.status)}`}>
                  {r.status}
                </span>
              </button>
            );
          })}
        </div>
      )}

      <div className="bg-[#0b0f19] p-5 rounded-xl border border-[#1f2d4d] space-y-3">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`px-3 py-1 rounded-full text-xs font-bold border ${getCategoryBadgeColor(run.category)}`}>
              [TOURNAMENT] WINNING SCRIPT: {run.winning_script?.title || "Selected Variant"}
            </span>
            <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold border ${getStatusBadgeStyle(run.status)}`}>
              STATUS: {run.status}
            </span>
            {run.github_run_url && (
              <a
                href={run.github_run_url}
                target="_blank"
                rel="noreferrer"
                className="flex items-center gap-1 text-[11px] font-bold text-[#00E5FF] hover:underline bg-blue-950/60 border border-blue-800/40 px-2.5 py-0.5 rounded-full"
              >
                GitHub Run #{run.github_run_number} <ExternalLink className="w-3 h-3" />
              </a>
            )}
          </div>
          <div className="flex items-center gap-3">
            {run.youtube_stats && (
              <div className="flex items-center gap-3 bg-[#131b2e] px-3 py-1.5 rounded-xl border border-[#1f2d4d] text-xs font-bold text-gray-300">
                <span className="flex items-center gap-1 text-[#00E5FF]">
                  <Eye className="w-3.5 h-3.5" /> {run.youtube_stats.views} Views
                </span>
                <span className="flex items-center gap-1 text-green-400">
                  <ThumbsUp className="w-3.5 h-3.5" /> {run.youtube_stats.likes}
                </span>
                <span className="flex items-center gap-1 text-yellow-400">
                  <MessageSquare className="w-3.5 h-3.5" /> {run.youtube_stats.comments}
                </span>
              </div>
            )}
            {run.youtube_url && (
              <a
                href={run.youtube_url}
                target="_blank"
                rel="noreferrer"
                className="flex items-center gap-2 bg-red-600/20 text-red-400 border border-red-500/40 px-4 py-1.5 rounded-xl text-xs font-bold hover:bg-red-600/30 transition-all"
              >
                <Youtube className="w-4 h-4" /> Watch Short
              </a>
            )}
          </div>
        </div>
        <p className="text-sm italic text-gray-200 bg-[#131b2e] p-4 rounded-lg border border-[#1f2d4d]">
          &quot;{run.winning_script?.text || "No text available"}&quot;
        </p>
      </div>

      <div className="space-y-3 pt-4 border-t border-[#1f2d4d]">
        <h4 className="text-sm font-bold uppercase tracking-wider text-[#00E5FF] flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-[#00E5FF]" />
          Deep Production Metadata Vault
        </h4>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
          <div className="bg-[#0b0f19] p-4 rounded-xl border border-[#1f2d4d] space-y-1.5">
            <span className="font-bold text-gray-400 block uppercase text-[10px]">Scraped Source Knowledge Origin</span>
            <a href={run.source_url} target="_blank" rel="noreferrer" className="text-[#00E5FF] hover:underline font-mono truncate block">
              {run.source_url || "https://en.wikipedia.org/wiki/Portal:Biology"}
            </a>
          </div>
          <div className="bg-[#0b0f19] p-4 rounded-xl border border-[#1f2d4d] space-y-1.5">
            <span className="font-bold text-gray-400 block uppercase text-[10px]">Background Audio Track</span>
            <span className="font-mono text-white block">{run.music_track || "dark_space_abyss.mp3"}</span>
          </div>
          <div className="bg-[#0b0f19] p-4 rounded-xl border border-[#1f2d4d] space-y-1.5">
            <span className="font-bold text-gray-400 block uppercase text-[10px]">Kokoro Neural Voice Actor</span>
            <span className="font-mono text-[#00FF66] block">{run.voice_actor || "am_fenrir (Kokoro-82M)"}</span>
          </div>
          <div className="bg-[#0b0f19] p-4 rounded-xl border border-[#1f2d4d] space-y-1.5">
            <span className="font-bold text-gray-400 block uppercase text-[10px]">Scraped Search Keywords</span>
            <div className="flex flex-wrap gap-1 mt-1">
              {(run.search_keywords || ["wildlife"]).map((kw, i) => (
                <span key={i} className="bg-blue-950/60 text-blue-300 border border-blue-800/40 px-2 py-0.5 rounded text-[10px]">
                  {kw}
                </span>
              ))}
            </div>
          </div>
          <div className="bg-[#0b0f19] p-4 rounded-xl border border-[#1f2d4d] space-y-1.5">
            <span className="font-bold text-gray-400 block uppercase text-[10px]">Visual Asset Mix &amp; Salience Zoom</span>
            <span className="font-mono text-yellow-300 block">{run.visual_asset_types || "Salience-Zoomed 4K Clips"}</span>
          </div>
          <div className="bg-[#0b0f19] p-4 rounded-xl border border-[#1f2d4d] space-y-1.5">
            <span className="font-bold text-gray-400 block uppercase text-[10px]">FFmpeg Subtitle &amp; ASS Engine</span>
            <span className="font-mono text-gray-200 block">{run.ass_subtitle_engine || "FFmpeg ASS Engine"}</span>
          </div>
          {run.llm_model && (
            <div className="bg-[#0b0f19] p-4 rounded-xl border border-[#1f2d4d] space-y-1.5">
              <span className="font-bold text-gray-400 block uppercase text-[10px]">LLM Model Engine</span>
              <span className="font-mono text-purple-300 block">{run.llm_model}</span>
            </div>
          )}
        </div>
      </div>

      <div className="space-y-3 pt-4 border-t border-[#1f2d4d]">
        <h4 className="text-sm font-bold uppercase tracking-wider text-gray-400">
          [TOURNAMENT] 5-Variant Auto-QA Tournament Breakdown
        </h4>
        <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
          {run.script_variants?.map((v) => {
            const isWinner = v.title === run.winning_script?.title;
            return (
              <div
                key={v.variant_id}
                className={`p-4 rounded-xl border flex flex-col justify-between space-y-3 ${
                  isWinner ? "bg-[#00FF66]/10 border-[#00FF66]/50 ring-1 ring-[#00FF66]/30" : "bg-[#0b0f19] border-[#1f2d4d]"
                }`}
              >
                <div>
                  <div className="flex justify-between items-center">
                    <span className="text-xs font-bold text-gray-400">Variant {v.variant_id}</span>
                    <span className={`text-xs font-bold px-2 py-0.5 rounded ${v.score >= 9 ? "bg-[#00FF66]/20 text-[#00FF66]" : "bg-yellow-500/20 text-yellow-400"}`}>
                      {v.score} / 10
                    </span>
                  </div>
                  <h5 className="text-xs font-bold text-white mt-2 line-clamp-2">{v.title}</h5>
                  <span className="text-[10px] uppercase font-mono text-gray-400 block mt-1">{v.angle}</span>
                  <p className="text-xs text-gray-300 mt-2 line-clamp-3 italic">&quot;{v.hook}&quot;</p>
                </div>
                <div className="pt-2 border-t border-[#1f2d4d]">
                  <p className="text-[11px] text-gray-400 line-clamp-3">{v.critique}</p>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {run.status === "FAILED" && (
        <div className="bg-red-950/30 border border-red-500/40 p-4 rounded-xl space-y-2">
          <div
            onClick={() => setShowErrorTrace(!showErrorTrace)}
            className="flex items-center justify-between cursor-pointer text-red-400 text-sm font-bold"
          >
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-5 h-5" />
              <span>Execution Traceback for GitHub Run #{run.github_run_number} (Click to Toggle)</span>
            </div>
            {showErrorTrace ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
          </div>
          {showErrorTrace && (
            <pre className="text-xs font-mono bg-black/60 p-4 rounded-lg text-red-300 overflow-x-auto border border-red-900/50 mt-2">
              {run.error_traceback || "No explicit traceback recorded."}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}
