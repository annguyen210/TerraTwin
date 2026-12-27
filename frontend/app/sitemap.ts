import type { MetadataRoute } from "next";

/**
 * Sitemap — để công cụ tìm kiếm index đúng các trang công khai.
 * TERRATWIN_PUBLIC_URL đặt khi deploy; mặc định localhost cho dev.
 */
const BASE = (process.env.NEXT_PUBLIC_SITE_URL || "https://terratwin-web.vercel.app").replace(/\/$/, "");

export default function sitemap(): MetadataRoute.Sitemap {
  const now = new Date();
  return [
    { url: `${BASE}/`, lastModified: now, changeFrequency: "daily", priority: 1 },
    { url: `${BASE}/eudr`, lastModified: now, changeFrequency: "weekly", priority: 0.95 },
    { url: `${BASE}/dung-thu`, lastModified: now, changeFrequency: "monthly", priority: 0.8 },
    { url: `${BASE}/mau`, lastModified: now, changeFrequency: "monthly", priority: 0.8 },
    { url: `${BASE}/so-do`, lastModified: now, changeFrequency: "monthly", priority: 0.7 },
    { url: `${BASE}/dat-coc`, lastModified: now, changeFrequency: "monthly", priority: 0.6 },
    { url: `${BASE}/kiem`, lastModified: now, changeFrequency: "monthly", priority: 0.7 },
    { url: `${BASE}/so-sanh`, lastModified: now, changeFrequency: "monthly", priority: 0.6 },
    { url: `${BASE}/chi-so-bao-hiem`, lastModified: now, changeFrequency: "monthly", priority: 0.6 },
    { url: `${BASE}/he-thong`, lastModified: now, changeFrequency: "weekly", priority: 0.6 },
    { url: `${BASE}/du-lieu`, lastModified: now, changeFrequency: "monthly", priority: 0.6 },
    { url: `${BASE}/kham-pha`, lastModified: now, changeFrequency: "monthly", priority: 0.6 },
    { url: `${BASE}/ban-do-lu`, lastModified: now, changeFrequency: "weekly", priority: 0.6 },
    { url: `${BASE}/gia-dat`, lastModified: now, changeFrequency: "monthly", priority: 0.6 },
    { url: `${BASE}/so-sanh-tin`, lastModified: now, changeFrequency: "monthly", priority: 0.6 },
    { url: `${BASE}/vay-von`, lastModified: now, changeFrequency: "monthly", priority: 0.6 },
    { url: `${BASE}/mo-hinh`, lastModified: now, changeFrequency: "monthly", priority: 0.6 },
    { url: `${BASE}/about`, lastModified: now, changeFrequency: "monthly", priority: 0.8 },
    { url: `${BASE}/pricing`, lastModified: now, changeFrequency: "monthly", priority: 0.6 },
    { url: `${BASE}/help`, lastModified: now, changeFrequency: "monthly", priority: 0.5 },
    { url: `${BASE}/privacy`, lastModified: now, changeFrequency: "yearly", priority: 0.3 },
    { url: `${BASE}/terms`, lastModified: now, changeFrequency: "yearly", priority: 0.3 },
  ];
}
