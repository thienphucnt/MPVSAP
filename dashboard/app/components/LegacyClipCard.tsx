"use client";

import React, { useState } from "react";
import { AlertTriangle, ChevronDown, ChevronUp, ExternalLink, Eye, MessageSquare, ThumbsUp, Youtube } from "lucide-react";
import { RunEntry, getCategoryBadgeColor, getStatusBadgeStyle } from "../types";

export function LegacyClipCard({
  run,
  index,
  selectedRunId,
}: {
  run: RunEntry;
  index: number;
  selectedRunId: string;
}) {
  const [showErrorTrace, setShowErrorTrace] = useState<boolean>(false);
  const isSelected = selectedRunId === run.id;

  return (
    <div className={`p-5 rounded-xl border space-y-4 transition-all ${isSelected ? "bg-[#131b2e] border-white ring-2 ring-white" : "bg-[#0b0f19] border-[#1f2d4d]"}`}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <a
              href={run.github_run_url || "https://github.com/thienphucnt/MPVSAP/actions"}
              target="_blank"
              rel="noreferrer"
              className="text-xs font-bold text-[#00E5FF] hover:underline font-mono flex items-center gap-1 bg-blue-950/60 border border-blue-800/40 px-2.5 py-0.5 rounded-full"
            >
              GitHub Run #{run.github_run_number || index + 1} ({run.timestamp.split("T")[1]?.substring(0, 5) || "00:00"} UTC) <ExternalLink className="w-3 h-3" />
            </a>
            <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold border ${getCategoryBadgeColor(run.category)}`}>
              {run.category}
            </span>
            <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold border ${getStatusBadgeStyle(run.status)}`}>
              {run.status}
            </span>
          </div>
          <h4 className="text-md font-bold text-white mt-2">{run.winning_script?.title || "Video Clip"}</h4>
        </div>

        <div className="flex flex-col items-end gap-1">
          <span className="text-xs font-bold px-2 py-0.5 rounded bg-yellow-500/20 text-yellow-400">
            Score: {run.script_variants?.[0]?.score || 5.2} / 10
          </span>
          {run.youtube_stats && (
            <div className="flex items-center gap-2 text-[11px] font-bold text-gray-300 bg-[#131b2e] px-2 py-0.5 rounded border border-[#1f2d4d] mt-1">
              <span className="flex items-center gap-0.5 text-[#00E5FF]">
                <Eye className="w-3 h-3" /> {run.youtube_stats.views}
              </span>
              <span className="flex items-center gap-0.5 text-green-400">
                <ThumbsUp className="w-3 h-3" /> {run.youtube_stats.likes}
              </span>
              <span className="flex items-center gap-0.5 text-yellow-400">
                <MessageSquare className="w-3 h-3" /> {run.youtube_stats.comments}
              </span>
            </div>
          )}
          {run.youtube_url && (
            <a href={run.youtube_url} target="_blank" rel="noreferrer" className="flex items-center gap-1 text-[11px] font-bold text-red-400 hover:underline mt-1">
              <Youtube className="w-3.5 h-3.5" /> Watch Short
            </a>
          )}
        </div>
      </div>

      <p className="text-xs italic text-gray-300 bg-[#131b2e] p-3 rounded-lg border border-[#1f2d4d]">
        &quot;{run.winning_script?.text || "No script text available"}&quot;
      </p>

      <div className="grid grid-cols-2 gap-2 text-[11px] pt-2 border-t border-[#1f2d4d]">
        <div>
          <span className="text-gray-400 font-bold block">Knowledge Source:</span>
          <a href={run.source_url} target="_blank" rel="noreferrer" className="text-[#00E5FF] hover:underline font-mono truncate block">
            {run.source_url}
          </a>
        </div>
        <div>
          <span className="text-gray-400 font-bold block">Audio Track:</span>
          <span className="font-mono text-gray-200">{run.music_track}</span>
        </div>
        <div>
          <span className="text-gray-400 font-bold block">Voice Engine:</span>
          <span className="font-mono text-[#00FF66]">{run.voice_actor}</span>
        </div>
        <div>
          <span className="text-gray-400 font-bold block">Visual Asset Mix:</span>
          <span className="font-mono text-yellow-300">{run.visual_asset_types}</span>
        </div>
      </div>

      {run.status === "FAILED" && (
        <div className="bg-red-950/40 border border-red-500/40 p-3 rounded-lg space-y-1.5 mt-2">
          <div onClick={() => setShowErrorTrace(!showErrorTrace)} className="flex items-center justify-between cursor-pointer text-red-400 text-xs font-bold">
            <div className="flex items-center gap-1.5">
              <AlertTriangle className="w-4 h-4 text-red-400" />
              <span>Traceback for GitHub Run #{run.github_run_number} (Click to Toggle)</span>
            </div>
            {showErrorTrace ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </div>
          {showErrorTrace && (
            <pre className="text-[11px] font-mono bg-black/70 p-3 rounded text-red-300 overflow-x-auto border border-red-900/50 mt-1">
              {run.error_traceback || "No explicit traceback recorded."}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}
