"use client";

import React, { useEffect, useState } from "react";
import {
  Activity,
  Bot,
  CheckCircle,
  Clock,
  Cpu,
  Eye,
  FileText,
  Film,
  ShieldCheck,
  Sparkles,
  ThumbsUp,
  TrendingUp,
  Video,
} from "lucide-react";
import rawRunHistory from "./data/run_history.json";
import { AnalyticsCharts, OpsChartDatum, UploadChartDatum } from "./components/AnalyticsCharts";
import { BotMaintenanceSection } from "./components/BotMaintenanceSection";
import { LegacyClipCard } from "./components/LegacyClipCard";
import { SelfHealingSection } from "./components/SelfHealingSection";
import { TournamentSection } from "./components/TournamentSection";
import {
  RunEntry,
  RunStatus,
  WorkflowType,
  getHeatmapTileStyle,
  getRunWinningScore,
} from "./types";

const initialRuns = rawRunHistory as RunEntry[];

export default function TelemetryDashboard() {
  const [runs] = useState<RunEntry[]>(initialRuns);
  const [selectedDate, setSelectedDate] = useState<string>(
    initialRuns.length > 0 ? initialRuns[initialRuns.length - 1].timestamp.split("T")[0] : ""
  );
  const [selectedRunId, setSelectedRunId] = useState<string>(
    initialRuns.length > 0 ? initialRuns[initialRuns.length - 1].id : ""
  );
  const [statusFilter, setStatusFilter] = useState<"ALL" | RunStatus>("ALL");
  const [heatmapStatusFilter, setHeatmapStatusFilter] = useState<Record<RunStatus, boolean>>({
    SUCCESS: true,
    FAILED: true,
    CANCELLED: true,
    SKIPPED: true,
  });
  const [workflowTab, setWorkflowTab] = useState<WorkflowType>("DAILY_SHORTS");

  const activeRuns = runs
    .filter((r) => {
      if (workflowTab === "ALL") return true;
      return (r.workflow_type || "DAILY_SHORTS") === workflowTab;
    })
    .sort((a, b) => (a.github_run_number || 0) - (b.github_run_number || 0));

  const runsByDate = activeRuns.reduce((acc, run) => {
    const dateKey = run.timestamp.split("T")[0];
    if (!acc[dateKey]) {
      acc[dateKey] = [];
    }
    acc[dateKey].push(run);
    return acc;
  }, {} as Record<string, RunEntry[]>);

  const availableDates = Object.keys(runsByDate).sort().reverse();

  useEffect(() => {
    if (availableDates.length > 0 && !runsByDate[selectedDate]) {
      const newest = availableDates[0];
      setSelectedDate(newest);
      if (runsByDate[newest]?.length > 0) {
        setSelectedRunId(runsByDate[newest][0].id);
      }
    }
  }, [workflowTab, availableDates, runsByDate, selectedDate]);

  const selectedDayRuns = (runsByDate[selectedDate] || [])
    .slice()
    .sort((a, b) => (a.github_run_number || 0) - (b.github_run_number || 0));
  const isTournamentDay =
    selectedDate >= "2026-07-22" || selectedDayRuns.some((r) => r.generation_mode === "5_VARIANT_TOURNAMENT");

  const filteredDayRuns = selectedDayRuns.filter((r) => {
    if (statusFilter === "ALL") return true;
    return r.status === statusFilter;
  });

  const totalRuns = activeRuns.length;
  const successfulRuns = activeRuns.filter((r) => r.status === "SUCCESS").length;
  const successRate = totalRuns > 0 ? ((successfulRuns / totalRuns) * 100).toFixed(1) : "100.0";
  const avgRenderTime =
    totalRuns > 0 ? (activeRuns.reduce((acc, r) => acc + r.render_time_seconds, 0) / totalRuns).toFixed(1) : "0.0";
  const isUploadWorkflow = workflowTab === "ALL" || workflowTab === "DAILY_SHORTS" || workflowTab === "WEEKLY_LONGFORM";

  const selectedRun = activeRuns.find((r) => r.id === selectedRunId) || selectedDayRuns[0];
  const selectedRunWinningScore = getRunWinningScore(selectedRun).toFixed(2);
  const totalYouTubeViews = activeRuns.reduce((acc, r) => acc + (r.youtube_stats?.views || 0), 0);
  const totalYouTubeLikes = activeRuns.reduce((acc, r) => acc + (r.youtube_stats?.likes || 0), 0);

  const chronologicalDates = Object.keys(runsByDate).sort();

  const uploadChartData: UploadChartDatum[] = chronologicalDates
    .map((date) => {
      const dayRuns = runsByDate[date].filter((r) => {
        const wf = r.workflow_type || "DAILY_SHORTS";
        return wf === "DAILY_SHORTS" || wf === "WEEKLY_LONGFORM";
      });
      if (dayRuns.length === 0) return null;
      return {
        date,
        topScore: Number(Math.max(...dayRuns.map((r) => getRunWinningScore(r))).toFixed(2)),
        renderTime: Number((dayRuns.reduce((a, b) => a + b.render_time_seconds, 0) / dayRuns.length).toFixed(1)),
        count: dayRuns.length,
      };
    })
    .filter((d): d is UploadChartDatum => d !== null);

  const opsChartData: OpsChartDatum[] = chronologicalDates
    .map((date) => {
      const dayRuns = runsByDate[date].filter((r) => {
        const wf = r.workflow_type || "DAILY_SHORTS";
        return wf === "SELF_HEALING" || wf === "BOT_MAINTENANCE";
      });
      if (dayRuns.length === 0) return null;
      return {
        date,
        execTime: Number((dayRuns.reduce((a, b) => a + b.render_time_seconds, 0) / dayRuns.length).toFixed(1)),
        passed: dayRuns.filter((r) => r.status === "SUCCESS").length,
        failed: dayRuns.filter((r) => r.status !== "SUCCESS").length,
      };
    })
    .filter((d): d is OpsChartDatum => d !== null);

  const getWorkflowIcon = (type?: string) => {
    switch (type) {
      case "WEEKLY_LONGFORM":
        return <Film className="w-3 h-3 text-purple-400" />;
      case "SELF_HEALING":
        return <ShieldCheck className="w-3 h-3 text-cyan-400" />;
      case "BOT_MAINTENANCE":
        return <Bot className="w-3 h-3 text-yellow-400" />;
      default:
        return <Video className="w-3 h-3 text-[#00FF66]" />;
    }
  };

  return (
    <div className="min-h-screen bg-[#0b0f19] text-gray-100 p-4 md:p-8 space-y-8">
      <header className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4 bg-[#131b2e] p-6 rounded-2xl border border-[#1f2d4d] shadow-xl">
        <div>
          <div className="flex items-center gap-3">
            <div className="p-2 bg-cyan-500/20 rounded-lg text-[#00E5FF]">
              <Activity className="w-6 h-6" />
            </div>
            <h1 className="text-2xl md:text-3xl font-extrabold tracking-tight text-white">
              MPVSAP Telemetry Control Center
            </h1>
          </div>
          <p className="text-sm text-gray-400 mt-1">
            Automated Video Pipeline Execution Logs &amp; Categorized Workflow Telemetry Analytics
          </p>
        </div>

        <div className="flex items-center gap-3">
          <span className="flex h-3 w-3 relative">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#00FF66] opacity-75"></span>
            <span className="relative inline-flex rounded-full h-3 w-3 bg-[#00FF66]"></span>
          </span>
          <span className="text-xs font-mono font-bold text-[#00FF66] bg-[#00FF66]/10 px-3 py-1.5 rounded-full border border-[#00FF66]/30">
            SYSTEM ONLINE
          </span>
        </div>
      </header>

      <div className="flex flex-wrap items-center gap-3 bg-[#131b2e] p-3 rounded-2xl border border-[#1f2d4d]">
        <span className="text-xs font-bold uppercase tracking-wider text-gray-400 ml-2">Workflow Category Filter:</span>
        <button
          onClick={() => setWorkflowTab("DAILY_SHORTS")}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all flex items-center gap-2 ${
            workflowTab === "DAILY_SHORTS" ? "bg-[#00FF66] text-black shadow-lg shadow-green-500/20" : "bg-[#0b0f19] text-gray-300 border border-[#1f2d4d] hover:text-white"
          }`}
        >
          <Video className="w-4 h-4 text-[#00FF66]" /> Daily Shorts ({runs.filter((r) => (r.workflow_type || "DAILY_SHORTS") === "DAILY_SHORTS").length})
        </button>
        <button
          onClick={() => setWorkflowTab("WEEKLY_LONGFORM")}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all flex items-center gap-2 ${
            workflowTab === "WEEKLY_LONGFORM" ? "bg-purple-500 text-white shadow-lg shadow-purple-500/20" : "bg-[#0b0f19] text-gray-300 border border-[#1f2d4d] hover:text-white"
          }`}
        >
          <Film className="w-4 h-4 text-purple-400" /> Weekly Long-Form ({runs.filter((r) => r.workflow_type === "WEEKLY_LONGFORM").length})
        </button>
        <button
          onClick={() => setWorkflowTab("SELF_HEALING")}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all flex items-center gap-2 ${
            workflowTab === "SELF_HEALING" ? "bg-cyan-500 text-black shadow-lg shadow-cyan-500/20" : "bg-[#0b0f19] text-gray-300 border border-[#1f2d4d] hover:text-white"
          }`}
        >
          <ShieldCheck className="w-4 h-4 text-cyan-400" /> AI Self-Healing ({runs.filter((r) => r.workflow_type === "SELF_HEALING").length})
        </button>
        <button
          onClick={() => setWorkflowTab("BOT_MAINTENANCE")}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all flex items-center gap-2 ${
            workflowTab === "BOT_MAINTENANCE" ? "bg-yellow-500 text-black shadow-lg shadow-yellow-500/20" : "bg-[#0b0f19] text-gray-300 border border-[#1f2d4d] hover:text-white"
          }`}
        >
          <Bot className="w-4 h-4 text-yellow-400" /> Bot &amp; Maintenance ({runs.filter((r) => r.workflow_type === "BOT_MAINTENANCE").length})
        </button>
        <button
          onClick={() => setWorkflowTab("ALL")}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all flex items-center gap-2 ${
            workflowTab === "ALL" ? "bg-[#00E5FF] text-black shadow-lg shadow-cyan-500/20" : "bg-[#0b0f19] text-gray-300 border border-[#1f2d4d] hover:text-white"
          }`}
        >
          <Activity className="w-4 h-4" /> All Pipelines ({runs.length})
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <div className="bg-[#131b2e] p-5 rounded-2xl border border-[#1f2d4d] space-y-2">
          <div className="flex justify-between items-center text-gray-400">
            <span className="text-xs font-bold uppercase tracking-wider">{isUploadWorkflow ? "Video Pipeline Runs" : "Diagnostic Runs"}</span>
            <FileText className="w-4 h-4 text-[#00E5FF]" />
          </div>
          <div className="text-3xl font-extrabold text-white">{totalRuns}</div>
          <span className="text-xs text-gray-400">Recorded for selected category</span>
        </div>

        <div className="bg-[#131b2e] p-5 rounded-2xl border border-[#1f2d4d] space-y-2">
          <div className="flex justify-between items-center text-gray-400">
            <span className="text-xs font-bold uppercase tracking-wider">Completion Rate</span>
            <CheckCircle className="w-4 h-4 text-[#00FF66]" />
          </div>
          <div className="text-3xl font-extrabold text-[#00FF66]">{successRate}%</div>
          <span className="text-xs text-gray-400">Success execution rate</span>
        </div>

        {isUploadWorkflow ? (
          <>
            <div className="bg-[#131b2e] p-5 rounded-2xl border border-[#1f2d4d] space-y-2">
              <div className="flex justify-between items-center text-gray-400">
                <span className="text-xs font-bold uppercase tracking-wider">YouTube Views</span>
                <Eye className="w-4 h-4 text-red-400" />
              </div>
              <div className="text-3xl font-extrabold text-red-400">{totalYouTubeViews.toLocaleString()}</div>
              <span className="text-xs text-gray-400">Portfolio channel views</span>
            </div>

            <div className="bg-[#131b2e] p-5 rounded-2xl border border-[#1f2d4d] space-y-2">
              <div className="flex justify-between items-center text-gray-400">
                <span className="text-xs font-bold uppercase tracking-wider">YouTube Likes</span>
                <ThumbsUp className="w-4 h-4 text-cyan-400" />
              </div>
              <div className="text-3xl font-extrabold text-cyan-400">{totalYouTubeLikes.toLocaleString()}</div>
              <span className="text-xs text-gray-400">Viewer engagements</span>
            </div>

            <div className="bg-[#131b2e] p-5 rounded-2xl border border-[#1f2d4d] space-y-2">
              <div className="flex justify-between items-center text-gray-400">
                <span className="text-xs font-bold uppercase tracking-wider">Selected Run Auto-QA Score</span>
                <Sparkles className="w-4 h-4 text-[#FFBF00]" />
              </div>
              <div className="text-3xl font-extrabold text-[#FFBF00]">{selectedRunWinningScore} / 10</div>
              <span className="text-xs text-gray-400">Run #{selectedRun?.github_run_number || "N/A"} winning score</span>
            </div>
          </>
        ) : (
          <>
            <div className="bg-[#131b2e] p-5 rounded-2xl border border-[#1f2d4d] space-y-2">
              <div className="flex justify-between items-center text-gray-400">
                <span className="text-xs font-bold uppercase tracking-wider">System Health Status</span>
                <ShieldCheck className="w-4 h-4 text-cyan-400" />
              </div>
              <div className="text-3xl font-extrabold text-cyan-400">0 Open Alerts</div>
              <span className="text-xs text-gray-400">Automated diagnostic checks</span>
            </div>

            <div className="bg-[#131b2e] p-5 rounded-2xl border border-[#1f2d4d] space-y-2">
              <div className="flex justify-between items-center text-gray-400">
                <span className="text-xs font-bold uppercase tracking-wider">Avg Healing Speed</span>
                <Clock className="w-4 h-4 text-yellow-400" />
              </div>
              <div className="text-3xl font-extrabold text-yellow-400">{avgRenderTime}s</div>
              <span className="text-xs text-gray-400">Diagnostic execution speed</span>
            </div>

            <div className="bg-[#131b2e] p-5 rounded-2xl border border-[#1f2d4d] space-y-2">
              <div className="flex justify-between items-center text-gray-400">
                <span className="text-xs font-bold uppercase tracking-wider">Self-Healing Uptime</span>
                <Cpu className="w-4 h-4 text-[#00FF66]" />
              </div>
              <div className="text-3xl font-extrabold text-[#00FF66]">100% Operational</div>
              <span className="text-xs text-gray-400">Auto-repair status index</span>
            </div>
          </>
        )}
      </div>

      <div className="bg-[#131b2e] p-6 rounded-2xl border border-[#1f2d4d] space-y-4">
        <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3">
          <div>
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <TrendingUp className="w-5 h-5 text-[#00E5FF]" />
              Pipeline Health Heatmap ({workflowTab === "ALL" ? "All Recorded Workflows" : workflowTab})
            </h2>
            <p className="text-xs text-gray-400 mt-0.5">Showing {activeRuns.length} executions for selected category tab.</p>
          </div>
          <div className="flex flex-wrap items-center gap-3 bg-[#0b0f19] p-2.5 rounded-xl border border-[#1f2d4d] text-xs font-bold">
            <span className="text-gray-400 uppercase text-[10px] tracking-wider mr-1">Filter Heatmap Status:</span>
            {(["SUCCESS", "FAILED", "CANCELLED", "SKIPPED"] as RunStatus[]).map((st) => {
              const labelClass =
                st === "SUCCESS"
                  ? "text-green-300"
                  : st === "FAILED"
                  ? "text-red-400"
                  : st === "CANCELLED"
                  ? "text-amber-400"
                  : "text-gray-300";
              const dotClass =
                st === "SUCCESS"
                  ? "bg-[#00FF66]"
                  : st === "FAILED"
                  ? "bg-red-500"
                  : st === "CANCELLED"
                  ? "bg-amber-500"
                  : "bg-gray-500";
              return (
                <label key={st} className="flex items-center gap-1.5 cursor-pointer bg-[#131b2e] px-2.5 py-1 rounded-lg border border-[#1f2d4d]">
                  <input
                    type="checkbox"
                    checked={heatmapStatusFilter[st]}
                    onChange={(e) => setHeatmapStatusFilter({ ...heatmapStatusFilter, [st]: e.target.checked })}
                    className="w-3.5 h-3.5 cursor-pointer"
                  />
                  <span className={`w-2.5 h-2.5 rounded-full ${dotClass} inline-block`}></span>
                  <span className={labelClass}>
                    {st.charAt(0) + st.slice(1).toLowerCase()} ({activeRuns.filter((r) => r.status === st).length})
                  </span>
                </label>
              );
            })}
            <button
              onClick={() => setHeatmapStatusFilter({ SUCCESS: true, FAILED: true, CANCELLED: true, SKIPPED: true })}
              className="text-[10px] text-[#00E5FF] hover:underline ml-1"
            >
              Select All
            </button>
          </div>
        </div>

        <div className="grid grid-cols-8 sm:grid-cols-12 md:grid-cols-16 gap-2">
          {activeRuns
            .filter((r) => heatmapStatusFilter[r.status])
            .map((r) => (
              <div
                key={r.id}
                onClick={() => {
                  setSelectedRunId(r.id);
                  setSelectedDate(r.timestamp.split("T")[0]);
                }}
                className={`h-10 rounded-lg border flex flex-col items-center justify-center cursor-pointer transition-all hover:scale-105 ${
                  selectedRunId === r.id ? "ring-2 ring-white scale-105" : ""
                } ${getHeatmapTileStyle(r.status)}`}
                title={`GitHub Run #${r.github_run_number} (${r.workflow_type || "DAILY_SHORTS"}) - ${r.status}`}
              >
                <div className="flex items-center gap-1 text-[11px] font-mono font-bold">
                  {getWorkflowIcon(r.workflow_type)}
                  <span>#{r.github_run_number}</span>
                </div>
              </div>
            ))}
        </div>
      </div>

      <AnalyticsCharts workflowTab={workflowTab} uploadChartData={uploadChartData} opsChartData={opsChartData} />

      {selectedDayRuns.length > 0 && (
        <div className="bg-[#131b2e] p-6 rounded-2xl border border-[#1f2d4d] space-y-6">
          <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
            <div>
              <h2 className="text-xl font-bold text-white flex items-center gap-2">
                <FileText className="w-5 h-5 text-[#00FF66]" />
                Daily Inspector Matrix &amp; Run History ({workflowTab})
              </h2>
              <p className="text-xs text-gray-400 mt-0.5">
                Date: <span className="font-bold text-white font-mono">{selectedDate}</span> | Runs in Category:{" "}
                <span className="font-bold text-[#00E5FF]">{selectedDayRuns.length} Runs</span> (
                {selectedDayRuns.filter((r) => r.status === "SUCCESS").length} Pass,{" "}
                {selectedDayRuns.filter((r) => r.status === "FAILED").length} Fail,{" "}
                {selectedDayRuns.filter((r) => r.status === "CANCELLED").length} Cancel,{" "}
                {selectedDayRuns.filter((r) => r.status === "SKIPPED").length} Skip)
              </p>
            </div>

            <div className="flex items-center gap-3">
              <span className="text-xs text-gray-400 font-bold uppercase">Select Date:</span>
              <select
                value={selectedDate}
                onChange={(e) => {
                  const newDate = e.target.value;
                  setSelectedDate(newDate);
                  if (runsByDate[newDate]?.length > 0) {
                    setSelectedRunId(runsByDate[newDate][0].id);
                  }
                }}
                className="bg-[#0b0f19] text-white border-2 border-[#00E5FF] px-4 py-2 rounded-xl text-sm font-bold focus:outline-none focus:ring-2 focus:ring-[#00E5FF]"
              >
                {availableDates.map((date) => {
                  const dayList = runsByDate[date];
                  const succCount = dayList.filter((r) => r.status === "SUCCESS").length;
                  const failCount = dayList.filter((r) => r.status === "FAILED").length;
                  const cancelCount = dayList.filter((r) => r.status === "CANCELLED").length;
                  const skipCount = dayList.filter((r) => r.status === "SKIPPED").length;
                  const parts: string[] = [];
                  if (succCount > 0) parts.push(`${succCount} Pass`);
                  if (failCount > 0) parts.push(`${failCount} Fail`);
                  if (cancelCount > 0) parts.push(`${cancelCount} Cancel`);
                  if (skipCount > 0) parts.push(`${skipCount} Skip`);
                  const summaryStr = parts.length > 0 ? parts.join(", ") : "0 Runs";
                  const isTourn = date >= "2026-07-22" || dayList.some((r) => r.generation_mode === "5_VARIANT_TOURNAMENT");
                  return (
                    <option key={date} value={date}>
                      DATE: {date} — {dayList.length} Runs ({summaryStr}) {isTourn ? "([TOURNAMENT])" : "([LEGACY])"}
                    </option>
                  );
                })}
              </select>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between bg-[#0b0f19] p-4 rounded-xl border border-[#1f2d4d] gap-4">
            <div className="flex items-center gap-3">
              <span className={`px-3 py-1 rounded-full text-xs font-bold border ${isTournamentDay ? "bg-purple-950/60 text-purple-300 border-purple-800/40" : "bg-cyan-950/60 text-cyan-300 border-cyan-800/40"}`}>
                {isTournamentDay ? "[TOURNAMENT] Modern 5-Variant Tournament Era" : "[LEGACY] Pre-Tournament Legacy Era"}
              </span>
              <span className="text-xs text-gray-400">
                {isTournamentDay
                  ? "1 high-input video/day produced with surplus compute time & Auto-QA tournament."
                  : "Daily multi-run execution output with individual pass/fail tracking."}
              </span>
            </div>

            {!isTournamentDay && (
              <div className="flex items-center gap-1 bg-[#131b2e] p-1 rounded-lg border border-[#1f2d4d]">
                {(["ALL", "SUCCESS", "FAILED", "CANCELLED", "SKIPPED"] as ("ALL" | RunStatus)[]).map((st) => {
                  const cnt = st === "ALL" ? selectedDayRuns.length : selectedDayRuns.filter((r) => r.status === st).length;
                  const activeBg =
                    st === "ALL"
                      ? "bg-[#00E5FF] text-black"
                      : st === "SUCCESS"
                      ? "bg-[#00FF66] text-black"
                      : st === "FAILED"
                      ? "bg-red-500 text-white"
                      : st === "CANCELLED"
                      ? "bg-amber-500 text-black"
                      : "bg-gray-500 text-white";
                  const label = st === "ALL" ? "All" : st.charAt(0) + st.slice(1).toLowerCase();
                  return (
                    <button
                      key={st}
                      onClick={() => setStatusFilter(st)}
                      className={`px-3 py-1 rounded text-xs font-bold transition-all ${statusFilter === st ? activeBg : "text-gray-400 hover:text-white"}`}
                    >
                      {label} ({cnt})
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {selectedRun?.workflow_type === "SELF_HEALING" || workflowTab === "SELF_HEALING" ? (
            <SelfHealingSection run={selectedRun || selectedDayRuns[0]} dayRuns={selectedDayRuns} onSelectRun={(id) => setSelectedRunId(id)} />
          ) : selectedRun?.workflow_type === "BOT_MAINTENANCE" || workflowTab === "BOT_MAINTENANCE" ? (
            <BotMaintenanceSection run={selectedRun || selectedDayRuns[0]} dayRuns={selectedDayRuns} onSelectRun={(id) => setSelectedRunId(id)} />
          ) : !isTournamentDay ? (
            <div className="space-y-6">
              <h3 className="text-sm font-bold uppercase tracking-wider text-gray-400">
                Execution Runs &amp; Video Clips ({filteredDayRuns.length} Shown)
              </h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {filteredDayRuns.map((run, i) => (
                  <LegacyClipCard key={run.id} run={run} index={i} selectedRunId={selectedRunId} />
                ))}
              </div>
            </div>
          ) : (
            <TournamentSection run={selectedRun || selectedDayRuns[0]} dayRuns={selectedDayRuns} onSelectRun={(id) => setSelectedRunId(id)} />
          )}
        </div>
      )}
    </div>
  );
}
