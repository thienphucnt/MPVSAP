"use client";

import React from "react";
import { Bot } from "lucide-react";
import { RunEntry } from "../types";

export function BotMaintenanceSection({
  run,
  dayRuns,
  onSelectRun,
}: {
  run: RunEntry;
  dayRuns: RunEntry[];
  onSelectRun: (id: string) => void;
}) {
  if (!run) return null;

  return (
    <div className="space-y-6">
      {dayRuns.length > 1 && (
        <div className="flex flex-wrap items-center gap-2 bg-[#0b0f19] p-3 rounded-xl border border-[#1f2d4d]">
          <span className="text-xs font-bold text-gray-400 uppercase mr-2">
            Select Bot Run ({dayRuns.length} Runs Today):
          </span>
          {dayRuns.map((r) => {
            const isSelected = r.id === run.id;
            return (
              <button
                key={r.id}
                onClick={() => onSelectRun(r.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold font-mono transition-all flex items-center gap-2 ${
                  isSelected
                    ? "bg-yellow-500 text-black ring-2 ring-white"
                    : "bg-[#131b2e] text-gray-300 border border-[#1f2d4d] hover:text-white"
                }`}
              >
                <Bot className="w-3.5 h-3.5 text-yellow-400" />
                <span>Bot Run #{r.github_run_number}</span>
              </button>
            );
          })}
        </div>
      )}

      <div className="bg-[#0b0f19] p-5 rounded-xl border border-yellow-500/40 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <span className="px-3 py-1 rounded-full text-xs font-bold bg-yellow-950/80 text-yellow-300 border border-yellow-800/40 flex items-center gap-1.5">
              <Bot className="w-4 h-4 text-yellow-400" />
              ANTIGRAVITY BOT MAINTENANCE #{run.github_run_number}
            </span>
            <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-green-500/20 text-green-400 border border-green-500/40">
              STATUS: HEALTHY
            </span>
          </div>
          <span className="text-xs font-mono text-gray-400 bg-[#131b2e] px-3 py-1.5 rounded-xl border border-[#1f2d4d]">
            Heartbeat Ping: {run.render_time_seconds}s
          </span>
        </div>
        <p className="text-sm font-mono text-yellow-100 bg-[#131b2e] p-4 rounded-lg border border-[#1f2d4d]">
          {run.winning_script?.text || "Automated repository heartbeat ping completed. All dependency caches and branch references intact."}
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
        <div className="bg-[#0b0f19] p-4 rounded-xl border border-[#1f2d4d] space-y-1">
          <span className="font-bold text-gray-400 uppercase text-[10px]">Repository State</span>
          <span className="font-mono text-white block">Clean Main Branch</span>
        </div>
        <div className="bg-[#0b0f19] p-4 rounded-xl border border-[#1f2d4d] space-y-1">
          <span className="font-bold text-gray-400 uppercase text-[10px]">Dependency Caches</span>
          <span className="font-mono text-green-400 block">Kokoro &amp; Playwright Intact</span>
        </div>
        <div className="bg-[#0b0f19] p-4 rounded-xl border border-[#1f2d4d] space-y-1">
          <span className="font-bold text-gray-400 uppercase text-[10px]">Maintenance Status</span>
          <span className="font-mono text-cyan-300 block">100% Operational</span>
        </div>
      </div>
    </div>
  );
}
