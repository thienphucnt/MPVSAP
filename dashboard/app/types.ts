export interface ScriptVariant {
  variant_id: number;
  angle: string;
  title: string;
  word_count: number;
  hook: string;
  score: number;
  critique: string;
}

export interface WinningScript {
  title: string;
  text: string;
  hashtags?: string[];
  color_theme?: string;
  score?: number;
}

export interface YouTubeStats {
  views: number;
  likes: number;
  comments: number;
  outlier_multiplier?: number;
}

export type WorkflowType =
  | "ALL"
  | "DAILY_SHORTS"
  | "WEEKLY_LONGFORM"
  | "SELF_HEALING"
  | "BOT_MAINTENANCE";

export type RunStatus = "SUCCESS" | "FAILED" | "CANCELLED" | "SKIPPED";

export interface RunEntry {
  id: string;
  github_run_number?: number;
  github_run_id?: number;
  github_run_url?: string;
  workflow_type?: Exclude<WorkflowType, "ALL">;
  timestamp: string;
  category: string;
  status: RunStatus;
  generation_mode?:
    | "5_VARIANT_TOURNAMENT"
    | "SINGLE_SCRIPT_LEGACY"
    | "LONGFORM_COMPILATION"
    | "SELF_HEALING_DIAGNOSTICS"
    | "BOT_MAINTENANCE"
    | "EXTRACTIVE_ZOO_CONTINUITY";
  daily_volume?: number;
  render_time_seconds: number;
  lufs_target: string;
  script_variants: ScriptVariant[];
  winning_script: WinningScript | null;
  youtube_url: string | null;
  youtube_stats?: YouTubeStats | null;
  error_traceback: string | null;
  source_url?: string;
  music_track?: string;
  search_keywords?: string[];
  voice_actor?: string;
  visual_asset_types?: string;
  ass_subtitle_engine?: string;
  llm_model?: string;
}

export function getRunWinningScore(run?: RunEntry): number {
  if (!run) return 8.5;
  if (run.script_variants && run.script_variants.length > 0) {
    return Math.max(...run.script_variants.map((v) => v.score));
  }
  if (run.winning_script && typeof run.winning_script.score === "number") {
    return run.winning_script.score;
  }
  return 8.5;
}

export function getCategoryBadgeColor(cat: string): string {
  const c = (cat || "").toLowerCase();
  if (c.includes("superpower") || c === "tech" || c.includes("tech")) {
    return "bg-[#00FF66]/20 text-[#00FF66] border-[#00FF66]/40";
  }
  if (
    c.includes("predator") ||
    c.includes("parasite") ||
    c.includes("venom") ||
    c === "history" ||
    c.includes("history")
  ) {
    return "bg-[#FFBF00]/20 text-[#FFBF00] border-[#FFBF00]/40";
  }
  if (
    c.includes("deep") ||
    c.includes("survivor") ||
    c === "space" ||
    c.includes("space")
  ) {
    return "bg-[#00E5FF]/20 text-[#00E5FF] border-[#00E5FF]/40";
  }
  return "bg-emerald-500/20 text-emerald-400 border-emerald-500/40";
}

export function getStatusBadgeStyle(st: string): string {
  switch (st) {
    case "SUCCESS":
      return "bg-[#00FF66]/20 text-[#00FF66] border-[#00FF66]/40";
    case "FAILED":
      return "bg-red-500/20 text-red-400 border-red-500/40";
    case "CANCELLED":
      return "bg-amber-500/20 text-amber-400 border-amber-500/40";
    case "SKIPPED":
      return "bg-gray-500/20 text-gray-400 border-gray-500/40";
    default:
      return "bg-gray-500/20 text-gray-300 border-gray-500/40";
  }
}

export function getHeatmapTileStyle(st: string): string {
  switch (st) {
    case "SUCCESS":
      return "bg-[#00FF66]/20 border-[#00FF66]/50 text-[#00FF66]";
    case "FAILED":
      return "bg-red-500/20 border-red-500/50 text-red-400";
    case "CANCELLED":
      return "bg-amber-500/20 border-amber-500/50 text-amber-400";
    case "SKIPPED":
      return "bg-gray-500/20 border-gray-500/50 text-gray-400";
    default:
      return "bg-gray-500/20 border-gray-500/50 text-gray-400";
  }
}
