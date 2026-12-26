"use client";

/**
 * NỀN QUỸ ĐẠO (v1.40.0, 26/12/2026) — chủ dự án: nền phải "xịn, đúng kiểu TerraTwin", có chuyển động nhưng "rất tĩnh", kèm
 * hiệu ứng Trái Đất, vệ tinh. TerraTwin = nhìn đất từ quỹ đạo, nên nền là: địa cầu lưới kinh–vĩ tuyến quay rất chậm ở góc dưới
 * phải + quầng khí quyển, ba vệ tinh (Sentinel-1 radar, Sentinel-2 quang học, …) bay theo quỹ đạo nghiêng với chùm quét chiếu
 * xuống, xung radar toả ra từ một điểm trên địa cầu, sao lấp lánh (chỉ giao diện tối). Chỉ là hình trang trí (aria-hidden),
 * không phải dữ liệu. Nhịp chậm (quỹ đạo 70–140 s, địa cầu 160 s/vòng); máy bật "giảm chuyển động" thì vẽ tĩnh.
 */
import { useEffect, useState } from "react";

const CX = 1290, CY = 1210, R = 640;          // địa cầu: chỉ lộ chỏm trên ở góc dưới phải
const MERIDIANS = 8;
const GLOBE_S = 160;                           // giây / vòng quay giả lập

// Sao: vị trí cố định (hạt giống) — không đổi giữa các lần vẽ, không nhảy khi hydrate
function stars(n: number) {
  let s = 20261226;
  const rnd = () => ((s = (s * 1103515245 + 12345) % 2147483648) / 2147483648);
  return Array.from({ length: n }, (_, i) => ({ x: rnd() * 1600, y: rnd() * 760, r: rnd() < 0.85 ? 0.8 : 1.5, d: (rnd() * 6).toFixed(2), k: i }));
}
const STARS = stars(90);

const ORBITS = [
  { rx: 1050, ry: 700, tilt: -20, dur: 110, phase: 0.62 },
  { rx: 1320, ry: 840, tilt: -36, dur: 150, phase: 0.78 },
  { rx: 900, ry: 560, tilt: -6, dur: 84, phase: 0.55 },
];
const ell = (rx: number, ry: number) => `M ${CX - rx} ${CY} a ${rx} ${ry} 0 1 0 ${2 * rx} 0 a ${rx} ${ry} 0 1 0 ${-2 * rx} 0`;

function Satellite() {
  return (
    <g className="ob-sat">
      <polygon className="ob-beam" points="0,-6 -26,-120 26,-120" />
      <rect x="-14" y="-2.2" width="9" height="4.4" rx="0.8" className="ob-panel" />
      <rect x="5" y="-2.2" width="9" height="4.4" rx="0.8" className="ob-panel" />
      <rect x="-4.5" y="-3.5" width="9" height="7" rx="1.6" className="ob-body" />
      <circle cx="0" cy="0" r="1.4" className="ob-led" />
    </g>
  );
}

export default function OrbitBackdrop() {
  const [still, setStill] = useState(false);
  useEffect(() => {
    const m = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    if (!m) return;
    setStill(m.matches);
    const on = () => setStill(m.matches);
    m.addEventListener?.("change", on);
    return () => m.removeEventListener?.("change", on);
  }, []);

  return (
    <div className="ob" aria-hidden="true">
      <svg viewBox="0 0 1600 1000" preserveAspectRatio="xMidYMid slice">
        <defs>
          <radialGradient id="ob-atmo" cx="50%" cy="50%" r="50%">
            <stop offset="84%" stopColor="var(--ob-atmo)" stopOpacity="0" />
            <stop offset="91%" stopColor="var(--ob-atmo)" stopOpacity=".55" />
            <stop offset="100%" stopColor="var(--ob-atmo)" stopOpacity="0" />
          </radialGradient>
          <radialGradient id="ob-globe" cx="40%" cy="20%" r="80%">
            <stop offset="0%" stopColor="var(--ob-globe-hi)" />
            <stop offset="100%" stopColor="var(--ob-globe-lo)" />
          </radialGradient>
          <clipPath id="ob-clip"><circle cx={CX} cy={CY} r={R} /></clipPath>
        </defs>

        {/* Sao */}
        <g className="ob-stars">
          {STARS.map((s) => <circle key={s.k} cx={s.x} cy={s.y} r={s.r} style={{ animationDelay: `${s.d}s` }} />)}
        </g>

        {/* Quầng khí quyển + địa cầu */}
        <circle cx={CX} cy={CY} r={R * 1.12} fill="url(#ob-atmo)" className="ob-atmo" />
        <circle cx={CX} cy={CY} r={R} fill="url(#ob-globe)" className="ob-globe" />
        <g clipPath="url(#ob-clip)" className="ob-grid">
          {[-0.82, -0.62, -0.4, -0.18, 0.04, 0.26].map((k) => <line key={k} x1={CX - R} x2={CX + R} y1={CY + k * R} y2={CY + k * R} />)}
          {Array.from({ length: MERIDIANS }, (_, i) => (
            <ellipse key={i} cx={CX} cy={CY} rx={R * Math.abs(Math.sin((i / MERIDIANS) * Math.PI))} ry={R}>
              {!still && <animate attributeName="rx" dur={`${GLOBE_S}s`} repeatCount="indefinite"
                                  begin={`-${(GLOBE_S / MERIDIANS) * i}s`} values={`${R};0;${R}`} keyTimes="0;0.5;1"
                                  calcMode="spline" keySplines="0.4 0 0.6 1;0.4 0 0.6 1" />}
            </ellipse>
          ))}
          {/* Điểm dữ liệu trên mặt đất (thửa đang canh) — nháy chậm */}
          {[[1040, 690], [1180, 640], [1330, 700], [1470, 760], [1120, 820], [1260, 880]].map(([x, y], i) => (
            <circle key={i} cx={x} cy={y} r="2.6" className="ob-dot" style={{ animationDelay: `${i * 0.9}s` }} />
          ))}
        </g>
        <circle cx={CX} cy={CY} r={R} className="ob-rim" />

        {/* Xung radar từ một điểm trên địa cầu */}
        <g className="ob-ping" transform="translate(1180 640)">
          <circle r="4" className="ob-ping-core" />
          {!still && [0, 1, 2].map((i) => (
            <circle key={i} r="4" className="ob-ping-ring">
              <animate attributeName="r" values="4;90" dur="7.5s" begin={`${i * 2.5}s`} repeatCount="indefinite" />
              <animate attributeName="opacity" values=".7;0" dur="7.5s" begin={`${i * 2.5}s`} repeatCount="indefinite" />
            </circle>
          ))}
        </g>

        {/* Quỹ đạo + vệ tinh */}
        {ORBITS.map((o, i) => (
          <g key={i} transform={`rotate(${o.tilt} ${CX} ${CY})`}>
            <path id={`ob-orbit-${i}`} d={ell(o.rx, o.ry)} className="ob-orbit" />
            <g>
              {still
                ? <g transform={`translate(${CX - o.rx * 0.7} ${CY - o.ry * 0.72})`}><Satellite /></g>
                : (
                  <>
                    <Satellite />
                    <animateMotion dur={`${o.dur}s`} repeatCount="indefinite" rotate="auto" begin={`-${o.dur * o.phase}s`}>
                      <mpath href={`#ob-orbit-${i}`} />
                    </animateMotion>
                  </>
                )}
            </g>
          </g>
        ))}
      </svg>
    </div>
  );
}
