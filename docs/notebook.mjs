// Draw a contour map on the cover. Each path is a closed loop around the peak.
function contour(level) {
  const path = [];
  for (let i = 0; i < 150; i += 1) {
    const t = (Math.PI * 2 * i) / 150;
    const scale = 10 + level * 4.5;
    const wave =
      0.1 * Math.sin(t * 3 + level * 0.06) +
      0.09 * Math.cos(t * 5) +
      0.025 * Math.cos(t * 11 + 0.11 * level);
    const x = 118 - 0.34 * level + scale * (1 + wave) * Math.cos(t);
    const y =
      166 +
      0.12 * level +
      scale * (0.77 + wave) * Math.sin(t) -
      (x - 118) * 0.46;
    path.push(`${x.toFixed(1)},${y.toFixed(1)}`);
  }
  return `<path d="M${path.join(" ")}Z" stroke-width="${level % 5 === 0 ? 1.6 : 0.85}"/>`;
}
const contours = Array.from({ length: 42 }, (_, i) => contour(i)).join("");
export const notebook = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 260 320">
  <defs>
    <linearGradient id="paper" x1="0" x2="1" y1="0" y2="0">
      <stop stop-color="#917563"/><stop offset=".15" stop-color="#fff0d7"/>
      <stop offset=".86" stop-color="#f8e5c5"/><stop offset="1" stop-color="#b49a81"/>
    </linearGradient>
    <linearGradient id="cloth" x1="0" x2="1" y1="0" y2="0">
      <stop stop-color="#983510"/><stop offset=".02" stop-color="#ed4914"/>
      <stop offset=".043" stop-color="#ff6729"/><stop offset=".08" stop-color="#fa5b19"/>
      <stop offset=".095" stop-color="#de4008"/><stop offset=".103" stop-color="#ff733e"/>
      <stop offset=".13" stop-color="#ff5715"/><stop offset=".98" stop-color="#ff641e"/>
      <stop offset="1" stop-color="#f44109"/>
    </linearGradient>
    <linearGradient id="band">
      <stop stop-color="#141311"/><stop offset=".15" stop-color="#32312e"/>
      <stop offset=".75" stop-color="#201f1e"/><stop offset="1" stop-color="#121111"/>
    </linearGradient>
    <clipPath id="cover"><rect width="164" height="229" rx="10"/></clipPath>
    <filter id="weave" x="0" y="0" width="100%" height="100%">
      <feTurbulence baseFrequency=".67" numOctaves="3" stitchTiles="stitch"/>
      <feColorMatrix type="saturate" values="0"/>
    </filter>
    <filter id="shade" x="-60%" y="-40%" width="250%" height="200%">
      <feGaussianBlur stdDeviation="10"/>
    </filter>
  </defs>
  <g transform="translate(23,67) rotate(-13) skewX(-3)">
    <rect width="163" height="219" x="3" y="20" rx="9" fill="#231704" opacity=".32" filter="url(#shade)"/>
    <rect x="1" y="12" width="164" height="229" rx="10" fill="#b23c13" stroke="#a83210"/>
    <rect width="163" height="226" x=".5" y="12" rx="10" fill="url(#paper)" stroke="#bc9975"/>
    <path d="M6 227h146q10 0 11-10M6 230h146q10 0 11-10M6 234h146q10 0 11-10M6 236h146q10 0 11-10" fill="none" stroke="#7e5b3e" stroke-width=".5" opacity=".7"/>
    <path d="M34 231h11v30l-5-5-6 4Z" fill="#24231e"/>
    <rect width="164" height="231" rx="10" fill="#bd3406"/>
    <g clip-path="url(#cover)">
      <rect width="164" height="229" fill="url(#cloth)"/>
      <g stroke="#772705" fill="none" opacity=".69">${contours}</g>
      <rect x="26" y="24" width="101" height="77" fill="#ff601d" stroke="#2d1f16" stroke-width="1.2"/>
      <g font-family="Arial,sans-serif" fill="#2a211a">
        <text x="33" y="49" font-size="23" font-weight="900" letter-spacing="-1">FIELD</text>
        <text x="33" y="71" font-size="23" font-weight="900" letter-spacing="-1">NOTES</text>
        <path d="M26 79h101" stroke="#2a211a"/>
        <text x="34" y="94" font-size="10" font-weight="700" letter-spacing="1.5">FN–01</text>
        <path d="M107 89h12m-6-6v12" stroke="#2a211a"/>
      </g>
      <rect width="164" height="229" filter="url(#weave)" opacity=".18"/>
    </g>
    <rect x="137" y="0" width="14" height="239" rx="3" opacity=".3" fill="#492310"/>
    <rect x="138" y="-1" width="11" height="242" rx="2" fill="url(#band)"/>
    <path d="M138 229h11" stroke="#484845" stroke-width="1.5"/>
  </g>
</svg>`;
