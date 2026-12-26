import React from 'react';
import { Grid } from 'lucide-react';

export default function CurrencyCorrelation({ correlationData = {} }) {
  const { currencies = [], matrix = {} } = correlationData;

  const getCellColor = (val) => {
    if (val === 1.0) return 'bg-surface-container-highest text-on-surface-variant';
    if (val > 0.6) return 'bg-tertiary-container text-on-tertiary-container font-bold';
    if (val > 0.2) return 'bg-tertiary-container/60 text-tertiary';
    if (val < -0.6) return 'bg-error-container text-on-error-container font-bold';
    if (val < -0.2) return 'bg-error-container/60 text-error';
    return 'bg-surface-container-low text-on-surface-variant';
  };

  return (
    <div className="p-5 rounded-3xl clay-card space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center space-x-2.5">
          <div className="p-2 rounded-xl bg-primary-fixed text-primary border border-primary/25 clay-pill">
            <Grid className="w-5 h-5" />
          </div>
          <div>
            <h4 className="text-sm font-headline font-bold text-on-surface">Currency Correlation Matrix</h4>
            <p className="text-[11px] text-on-surface-variant">Inter-market Forex Correlation Co-efficient (-1.0 to +1.0)</p>
          </div>
        </div>
        <div className="flex items-center space-x-3 text-[11px] text-on-surface-variant">
          <span className="flex items-center space-x-1.5">
            <span className="w-3 h-3 rounded-full bg-tertiary-container border border-tertiary/30"></span>
            <span>Positive (+1)</span>
          </span>
          <span className="flex items-center space-x-1.5">
            <span className="w-3 h-3 rounded-full bg-error-container border border-error/30"></span>
            <span>Inverse (-1)</span>
          </span>
        </div>
      </div>

      <div className="overflow-x-auto rounded-2xl neu-inset p-1">
        <table className="w-full text-center border-collapse text-xs font-mono">
          <thead>
            <tr className="border-b border-outline-variant/60 text-on-surface-variant">
              <th className="py-2.5 px-3 text-left">CCY</th>
              {currencies.map((c) => (
                <th key={c} className="py-2.5 px-3 font-bold text-on-surface">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-outline-variant/40">
            {currencies.map((rowCcy) => (
              <tr key={rowCcy} className="hover:bg-white/[0.04]">
                <td className="py-2.5 px-3 text-left font-bold text-on-surface">
                  {rowCcy}
                </td>
                {currencies.map((colCcy) => {
                  const val = matrix[rowCcy] ? matrix[rowCcy][colCcy] : 0;
                  return (
                    <td
                      key={colCcy}
                      className={`py-2.5 px-3 transition-colors rounded-lg ${getCellColor(val)}`}
                    >
                      {val !== undefined ? (val > 0 && val !== 1 ? `+${val.toFixed(2)}` : val.toFixed(2)) : '0.00'}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
