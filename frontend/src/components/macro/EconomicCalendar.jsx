import React from 'react';
import { Calendar, Clock } from 'lucide-react';

export default function EconomicCalendar({ events = [] }) {
  return (
    <div className="p-5 rounded-3xl clay-card space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center space-x-2.5">
          <div className="p-2 rounded-xl bg-primary-fixed text-primary border border-primary/25 clay-pill">
            <Calendar className="w-5 h-5" />
          </div>
          <div>
            <h4 className="text-sm font-headline font-bold text-on-surface">Macro Economic Calendar</h4>
            <p className="text-[11px] text-on-surface-variant">High Impact News & Central Bank Releases</p>
          </div>
        </div>
        <span className="text-[11px] font-mono text-on-tertiary-container bg-tertiary-container border border-tertiary/25 px-2.5 py-0.5 rounded-full clay-pill font-semibold">
          Live Sync
        </span>
      </div>

      <div className="space-y-2.5">
        {events.map((evt) => {
          const isHigh = evt.impact === 'HIGH';
          return (
            <div
              key={evt.id}
              className="p-3.5 rounded-2xl neu-inset flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs transition-colors"
            >
              <div className="flex items-start space-x-3">
                <span className="w-12 text-center py-1 rounded-xl neu-btn font-mono font-bold text-[11px] text-on-surface">
                  {evt.currency}
                </span>
                <div>
                  <div className="font-semibold text-on-surface">{evt.event}</div>
                  <p className="text-[11px] text-on-surface-variant mt-0.5">{evt.description}</p>
                </div>
              </div>

              <div className="flex items-center space-x-4 sm:flex-shrink-0 self-end sm:self-auto font-mono text-[11px]">
                <div className="text-right">
                  <span className="text-on-surface-variant text-[10px] block">Forecast</span>
                  <span className="font-bold text-on-surface">{evt.forecast}</span>
                </div>

                <div className="text-right">
                  <span className="text-on-surface-variant text-[10px] block">Previous</span>
                  <span className="text-on-surface-variant">{evt.previous}</span>
                </div>

                <span
                  className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider border clay-pill ${
                    isHigh
                      ? 'bg-error-container text-on-error-container border-error/25'
                      : 'bg-[#241e11] text-[#e6b34b] border-[#e6b34b]/25'
                  }`}
                >
                  {evt.impact}
                </span>

                <div className="flex items-center space-x-1 text-on-surface-variant">
                  <Clock className="w-3 h-3 text-secondary" />
                  <span>{evt.time}</span>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
