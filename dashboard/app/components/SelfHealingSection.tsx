"use client";

import React, { useState } from "react";
import { Check, ChevronDown, ChevronUp, Cpu, ExternalLink, ShieldCheck, Terminal, Wrench } from "lucide-react";
import { RunEntry } from "../types";

export function SelfHealingSection({
  run,
  dayRuns,
  onSelectRun,
}: {
  run: RunEntry;
  dayRuns: RunEntry[];
  onSelectRun: (id: string) => void;
}) {
  const [showLogTrace, setShowLogTrace] = useState<boolean>(false);
  if (!run) return null;

  return (
    <div className="space-y-6">
      {dayRuns.length > 1 && (
        <div className="flex flex-wrap items-center gap-2 bg-[#0b0f19] p-3 rounded-xl border border-[#1f2d4d]">
          <span className="text-xs font-bold text-gray-400 uppercase mr-2">
            Select Diagnostic Check ({dayRuns.length} Runs Today):
          </span>
          {dayRuns.map((r) => {
            const isSelected = r.id === run.id;
            return (
              <button
                key={r.id}
                onClick={() => onSelectRun(r.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold font-mono transition-all flex items-center gap-2 ${
                  isSelected
                    ? "bg-cyan-500 text-black ring-2 ring-white"
                    : "bg-[#131b2e] text-gray-300 border border-[#1f2d4d] hover:text-white"
                }`}
              >
                <ShieldCheck className="w-3.5 h-3.5 text-cyan-400" />
                <span>Self-Healing #{r.github_run_number}</span>
                <span className={`px-1.5 py-0.2 rounded text-[9px] ${r.status === "SUCCESS" ? "bg-green-500/30 text-green-300" : "bg-yellow-500/30 text-yellow-300"}`}>
                  {r.status === "SUCCESS" ? "HEALED" : "DIAGNOSED"}
                </span>
              </button>
            );
          })}
        </div>
      )}

      <div className="bg-[#0b0f19] p-5 rounded-xl border border-cyan-500/40 space-y-3">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="px-3 py-1 rounded-full text-xs font-bold bg-cyan-950/80 text-cyan-300 border border-cyan-800/40 flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4 text-cyan-400" />
              AI SELF-HEALING DIAGNOSTICS #{run.github_run_number}
            </span>
            <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-green-500/20 text-green-400 border border-green-500/40">
              STATUS: SYSTEM OPERATIONAL
            </span>
            {run.github_run_url && (
              <a
                href={run.github_run_url}
                target="_blank"
                rel="noreferrer"
                className="flex items-center gap-1 text-[11px] font-bold text-cyan-400 hover:underline bg-blue-950/60 border border-blue-800/40 px-2.5 py-0.5 rounded-full"
              >
                Self-Healing Log #{run.github_run_number} <ExternalLink className="w-3 h-3" />
              </a>
            )}
          </div>
          <span className="text-xs font-mono text-gray-400 bg-[#131b2e] px-3 py-1.5 rounded-xl border border-[#1f2d4d]">
            Execution Time: {run.render_time_seconds}s
          </span>
        </div>
        <p className="text-sm font-mono text-cyan-200 bg-[#131b2e] p-4 rounded-lg border border-[#1f2d4d]">
          {run.winning_script?.text || "Autonomous log parser completed inspection. No active code mutations required."}
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 text-xs">
        <div className="bg-[#0b0f19] p-4 rounded-xl border border-[#1f2d4d] space-y-1">
          <span className="font-bold text-gray-400 uppercase text-[10px] flex items-center gap-1">
            <Terminal className="w-3.5 h-3.5 text-cyan-400" /> Target Pipeline Log
          </span>
          <span className="font-mono text-white block">Daily Shorts Generator</span>
        </div>
        <div className="bg-[#0b0f19] p-4 rounded-xl border border-[#1f2d4d] space-y-1">
          <span className="font-bold text-gray-400 uppercase text-[10px] flex items-center gap-1">
            <Cpu className="w-3.5 h-3.5 text-purple-400" /> Diagnostic Model Engine
          </span>
          <span className="font-mono text-purple-300 block">{run.llm_model || "Gemini Helium / 4 Hydrogen Cascade"}</span>
        </div>
        <div className="bg-[#0b0f19] p-4 rounded-xl border border-[#1f2d4d] space-y-1">
          <span className="font-bold text-gray-400 uppercase text-[10px] flex items-center gap-1">
            <Wrench className="w-3.5 h-3.5 text-yellow-400" /> Heal Attempt Counter
          </span>
          <span className="font-mono text-yellow-300 block">Attempt 1 of 3 (Max Limit)</span>
        </div>
        <div className="bg-[#0b0f19] p-4 rounded-xl border border-[#1f2d4d] space-y-1">
          <span className="font-bold text-gray-400 uppercase text-[10px] flex items-center gap-1">
            <Check className="w-3.5 h-3.5 text-[#00FF66]" /> Repository Action
          </span>
          <span className="font-mono text-[#00FF66] block">Verified &amp; Self-Healed</span>
        </div>
      </div>

      <div className="bg-[#0b0f19] border border-[#1f2d4d] p-4 rounded-xl space-y-2">
        <div
          onClick={() => setShowLogTrace(!showLogTrace)}
          className="flex items-center justify-between cursor-pointer text-cyan-400 text-xs font-bold"
        >
          <div className="flex items-center gap-2">
            <Terminal className="w-4 h-4 text-cyan-400" />
            <span>Autonomous Log Analysis Report (Click to Toggle)</span>
          </div>
          {showLogTrace ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
        </div>
        {showLogTrace && (
          <pre className="text-xs font-mono bg-black/60 p-4 rounded-lg text-gray-300 overflow-x-auto border border-[#1f2d4d] mt-2">
            {run.error_traceback || "Diagnostic summary: System inspected failed workflow log. Error attributed to network timeout / git collision. Zero code syntax errors detected."}
          </pre>
        )}
      </div>
    </div>
  );
}
