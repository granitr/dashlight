"use client";

import * as React from "react";

/**
 * Dashlight logo: a "D" shaped like a gauge housing with an amber needle (the light).
 * At 32 px and below a simplified version without tick marks is drawn so it stays crisp.
 */
export function Logo({ size = 32, className }: { size?: number; className?: string }) {
  const id = React.useId().replace(/:/g, "");
  const smallVariant = size <= 32;
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" className={className} role="img" aria-label="Dashlight">
      {smallVariant ? (
        <><defs><linearGradient id={`${id}-bgd`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#10233a"/><stop offset="1" stopColor="#070b12"/></linearGradient>
<linearGradient id={`${id}-dcy`} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#67e8f9"/><stop offset="1" stopColor="#06b6d4"/></linearGradient>
<radialGradient id={`${id}-tip`}><stop offset="0" stopColor="#fef3c7"/><stop offset=".35" stopColor="#fbbf24" stopOpacity=".9"/><stop offset="1" stopColor="#f59e0b" stopOpacity="0"/></radialGradient></defs><rect width="64" height="64" rx="15" fill={"url(#" + id + "-bgd)"}/><rect x=".75" y=".75" width="62.5" height="62.5" rx="14.25" fill="none" stroke="#fff" strokeOpacity=".08" strokeWidth="1.5"/><path d="M17.5 13.5h12.5a18.5 18.5 0 0 1 0 37H17.5z" fill="none" stroke={"url(#" + id + "-dcy)"} strokeWidth="6.6" strokeLinejoin="round"/>
<circle cx="37" cy="27.5" r="8" fill={"url(#" + id + "-tip)"}/>
<path d="M26 39L36.4 28.2" stroke="#fbbf24" strokeWidth="4.8" strokeLinecap="round"/></>
      ) : (
        <><defs><linearGradient id={`${id}-bgd`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#10233a"/><stop offset="1" stopColor="#070b12"/></linearGradient>
<linearGradient id={`${id}-dcy`} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#67e8f9"/><stop offset="1" stopColor="#06b6d4"/></linearGradient>
<radialGradient id={`${id}-tip`}><stop offset="0" stopColor="#fef3c7"/><stop offset=".35" stopColor="#fbbf24" stopOpacity=".9"/><stop offset="1" stopColor="#f59e0b" stopOpacity="0"/></radialGradient></defs><rect width="64" height="64" rx="15" fill={"url(#" + id + "-bgd)"}/><rect x=".75" y=".75" width="62.5" height="62.5" rx="14.25" fill="none" stroke="#fff" strokeOpacity=".08" strokeWidth="1.5"/><path d="M18 14h12a18 18 0 0 1 0 36H18z" fill="none" stroke={"url(#" + id + "-dcy)"} strokeWidth="5.2" strokeLinejoin="round"/>
<g stroke="#a5f3fc" strokeOpacity=".75" strokeWidth="2.2" strokeLinecap="round"><path d="M26.00 24.50L26.00 20.80"/><path d="M31.55 25.60L32.96 22.19"/><path d="M39.40 33.45L42.81 32.04"/><path d="M40.50 39.00L44.20 39.00"/></g>
<circle cx="37.3" cy="27.3" r="7.5" fill={"url(#" + id + "-tip)"}/>
<path d="M26 39L36.6 28" stroke="#fbbf24" strokeWidth="3.6" strokeLinecap="round"/>
<circle cx="26" cy="39" r="3.7" fill="#fbbf24"/><circle cx="26" cy="39" r="1.35" fill="#0b1220"/></>
      )}
    </svg>
  );
}
