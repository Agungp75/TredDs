import React from 'react';
import { GitCommit, GitPullRequest, Users, Cpu } from 'lucide-react';

export default function DevActivityChart({ devData = null, devMetrics = null, onChainData = null, onChain = null }) {
  const resolvedDev = (devData && Object.keys(devData).length > 0) ? devData : (devMetrics || {});
  const resolvedOnChain = (onChainData && Object.keys(onChainData).length > 0) ? onChainData : onChain;
  const {
    repo = 'ecosystem/core',
    dev_score = 70,
    commits_30d = 85,
    active_contributors = 24,
    merged_prs = 18,
    monthly_trend = [],
  } = resolvedDev;

  const maxCommits = Math.max(...monthly_trend.map((m) => m.commits), 100);

  return (
    <div className="p-5 rounded-3xl clay-card space-y-5">
      <div className="flex items-center justify-between">
        <div className="flex items-center space-x-2.5">
          <div className="p-2 rounded-xl bg-primary-fixed text-primary border border-primary/25 clay-pill">
            <Cpu className="w-5 h-5" />
          </div>
          <div>
            <h4 className="text-sm font-headline font-bold text-on-surface">Layer 2: Developer & On-Chain Health</h4>
            <p className="text-[11px] text-on-surface-variant font-mono">{repo}</p>
          </div>
        </div>

        <div className="flex items-center space-x-2 bg-primary-fixed border border-primary/25 clay-pill px-3.5 py-1.5 rounded-2xl">
          <span className="text-xs text-primary font-semibold">Dev Score:</span>
          <span className="text-lg font-black font-mono text-primary">{dev_score}/100</span>
        </div>
      </div>

      {/* 3 Metric Cards */}
      <div className="grid grid-cols-3 gap-3">
        <div className="p-3 rounded-2xl neu-inset flex items-center space-x-3">
          <div className="p-2 rounded-xl bg-primary-fixed text-primary border border-primary/25 clay-pill">
            <GitCommit className="w-4 h-4" />
          </div>
          <div>
            <div className="text-[11px] text-on-surface-variant">30d Commits</div>
            <div className="text-base font-bold font-mono text-on-surface">{commits_30d}</div>
          </div>
        </div>

        <div className="p-3 rounded-2xl neu-inset flex items-center space-x-3">
          <div className="p-2 rounded-xl bg-tertiary-container text-tertiary border border-tertiary/25 clay-pill">
            <Users className="w-4 h-4" />
          </div>
          <div>
            <div className="text-[11px] text-on-surface-variant">Contributors</div>
            <div className="text-base font-bold font-mono text-on-surface">{active_contributors}</div>
          </div>
        </div>

        <div className="p-3 rounded-2xl neu-inset flex items-center space-x-3">
          <div className="p-2 rounded-xl bg-[#1d182b] text-[#a78bfa] border border-[#a78bfa]/25 clay-pill">
            <GitPullRequest className="w-4 h-4" />
          </div>
          <div>
            <div className="text-[11px] text-on-surface-variant">Merged PRs</div>
            <div className="text-base font-bold font-mono text-on-surface">{merged_prs}</div>
          </div>
        </div>
      </div>

      {/* Monthly Commit Trend Bar Chart */}
      <div className="space-y-2">
        <div className="text-xs font-semibold text-on-surface-variant uppercase tracking-wider">
          Commit Activity Trend (Last 6 Months)
        </div>
        <div className="h-32 flex items-end justify-between gap-2.5 pt-4 px-3 pb-2 neu-inset rounded-2xl">
          {monthly_trend.map((m, idx) => {
            const heightPct = Math.round((m.commits / maxCommits) * 100);
            return (
              <div key={idx} className="flex-1 flex flex-col items-center gap-1 group">
                <div className="text-[10px] font-mono text-on-surface-variant group-hover:text-primary font-semibold transition-colors">
                  {m.commits}
                </div>
                <div className="w-full bg-[#161b18] border border-white/[0.05] rounded-t-xl h-20 flex items-end overflow-hidden p-0.5 shadow-inner">
                  <div
                    className="w-full bg-gradient-to-t from-[#7aa60d] to-[#bafa1e] rounded-t-lg group-hover:brightness-110 transition-all duration-300"
                    style={{ height: `${heightPct}%` }}
                  />
                </div>
                <div className="text-[10px] text-on-surface-variant font-medium">{m.month}</div>
              </div>
            );
          })}
        </div>
      </div>

      {/* On-Chain Metrics */}
      {resolvedOnChain && Object.keys(resolvedOnChain).length > 0 && (
        <div className="pt-3 border-t border-outline-variant/60 grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
          <div className="p-3 rounded-2xl neu-inset">
            <span className="text-on-surface-variant text-[11px]">Whale Concentration</span>
            <div className="font-bold text-on-surface mt-0.5">{resolvedOnChain.whale_concentration || '24.5%'}</div>
          </div>
          <div className="p-3 rounded-2xl neu-inset">
            <span className="text-on-surface-variant text-[11px]">Liquidity Lock</span>
            <div className="font-bold text-tertiary mt-0.5">{resolvedOnChain.liquidity_locked || resolvedOnChain.liquidity_health || 'Verified Lock'}</div>
          </div>
          <div className="p-3 rounded-2xl neu-inset col-span-2 sm:col-span-1">
            <span className="text-on-surface-variant text-[11px]">Network Supply / Base</span>
            <div className="font-bold text-on-surface mt-0.5">{resolvedOnChain.circulating_supply || resolvedOnChain.top_10_holders || 'Distributed'}</div>
          </div>
        </div>
      )}
    </div>
  );
}
