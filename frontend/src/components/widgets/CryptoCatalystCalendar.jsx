import React, { useEffect, useState } from 'react';
import apiClient from '../../services/api';

export default function CryptoCatalystCalendar() {
  const [data, setData] = useState(null);

  useEffect(() => {
    let mounted = true;
    apiClient
      .get('/screener/catalyst-calendar')
      .then((res) => {
        if (mounted) setData(res.data);
      })
      .catch(() => {});
    return () => {
      mounted = false;
    };
  }, []);

  const events = data?.events || [];

  return (
    <div className="clay-card rounded-3xl p-5 space-y-4">
      <div className="flex items-center justify-between border-b border-outline-variant/60 pb-3">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-xl bg-primary-fixed text-primary border border-primary/25 clay-pill">
            <span className="material-symbols-outlined text-[18px]">schedule</span>
          </div>
          <div>
            <h3 className="text-sm font-headline font-bold text-on-surface uppercase tracking-wider">
              MEXC Funding Settlement & Crypto Catalysts
            </h3>
            <p className="text-[11px] text-on-surface-variant">
              Siklus Settlement Funding 8-Jam, Token Unlock & Jendela Volatilitas
            </p>
          </div>
        </div>
        {data?.next_funding_settlement && (
          <span className="px-2.5 py-1 text-[10px] font-mono font-bold rounded-full bg-[#241e11] text-[#e6b34b] border border-[#e6b34b]/25 clay-pill">
            Next: {data.next_funding_settlement}
          </span>
        )}
      </div>

      <div className="space-y-2.5">
        {events.map((ev) => (
          <div
            key={ev.id}
            className="p-3.5 rounded-2xl neu-inset space-y-1"
          >
            <div className="flex items-center justify-between text-[11px] font-mono">
              <span className="text-primary font-bold">{ev.asset}</span>
              <span
                className={`px-2 py-0.5 rounded-full text-[9px] font-bold border clay-pill ${
                  ev.impact === 'HIGH'
                    ? 'bg-error-container text-on-error-container border-error/25'
                    : 'bg-[#241e11] text-[#e6b34b] border-[#e6b34b]/25'
                }`}
              >
                {ev.impact} IMPACT • {ev.time}
              </span>
            </div>
            <div className="text-xs font-semibold text-on-surface">{ev.event}</div>
            <p className="text-[11px] text-on-surface-variant leading-snug">{ev.detail}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
