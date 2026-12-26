import React from 'react';

/**
 * AtredLogo
 * Logo resmi ATRED dengan palet Dark Matte Obsidian & Acid-Lime.
 */
export default function AtredLogo({ className = "h-8 w-auto", size = 32 }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 120 120"
      fill="none"
      width={size}
      height={size}
      className={className}
    >
      <defs>
        <linearGradient id="atredObsidianBg" x1="12" y1="10" x2="108" y2="112" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#1b211e" />
          <stop offset="100%" stopColor="#0d100f" />
        </linearGradient>
      </defs>
      <rect width="120" height="120" rx="28" fill="url(#atredObsidianBg)" stroke="#2b3430" strokeWidth="2.5" />
      <path
        d="M24 88 L44 48 L62 70 L82 32 L96 46"
        stroke="#bafa1e"
        strokeWidth="6.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="82" cy="32" r="7" fill="#bafa1e" stroke="#0d100f" strokeWidth="2.5" />
      <path d="M82 32 L96 46" stroke="#4ade80" strokeWidth="4.5" strokeLinecap="round" />
      <path d="M28 92 C45 92, 75 92, 92 92" stroke="#46524c" strokeWidth="2.5" strokeDasharray="4 4" />
    </svg>
  );
}
