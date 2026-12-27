"use client";
/**
 * v1.52.0 — ĐẦU TRANG TÍNH NĂNG dùng chung cho các luồng mới (/di-xem, /thiet-hai…): ô biểu tượng phát sáng theo màu của
 * luồng, nhãn nhỏ, tiêu đề, một câu nói tính năng giải quyết gì, và 3 bước đánh số nối bằng đường — người mới nhìn là hiểu
 * phải làm gì, thay cho một dòng chữ trơn.
 */
import type { ReactNode } from "react";

export type HeroStep = { title: string; text: string };

export default function FeatureHero({ icon, eyebrow, title, lede, steps, tone = "accent", aside }: {
  icon: ReactNode; eyebrow: string; title: string; lede: string; steps: HeroStep[]; tone?: "accent" | "gold" | "water" | "ok";
  aside?: ReactNode;
}) {
  return (
    <header className={`fh fh-${tone}`}>
      <div className="fh-orb" aria-hidden="true" />
      <div className="fh-top">
        <span className="fh-icon" aria-hidden="true">{icon}</span>
        <div className="fh-txt">
          <p className="fh-eyebrow">{eyebrow}</p>
          <h1 className="fh-title">{title}</h1>
          <p className="fh-lede">{lede}</p>
        </div>
        {aside && <div className="fh-aside">{aside}</div>}
      </div>
      <ol className="fh-steps">
        {steps.map((s, i) => (
          <li key={i} style={{ ["--i" as string]: i }}>
            <span className="fh-n">{i + 1}</span>
            <span className="fh-st"><b>{s.title}</b><small>{s.text}</small></span>
          </li>
        ))}
      </ol>
    </header>
  );
}

/** Khung chờ có ánh sáng chạy — thay cho chữ "Đang tải…". `lines` dòng, dòng cuối ngắn hơn. */
export function Skeleton({ lines = 3, label }: { lines?: number; label: string }) {
  return (
    <div className="sk-wrap" role="status" aria-label={label}>
      {Array.from({ length: lines }, (_, i) => <span key={i} className="sk" style={{ width: i === lines - 1 ? "58%" : `${92 - i * 6}%` }} />)}
      <span className="sr-only">{label}</span>
    </div>
  );
}
