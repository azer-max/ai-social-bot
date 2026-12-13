import { Bot, Sparkles } from "lucide-react";

const TikTok = ({ size }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden>
    <path d="M16.6 5.82A4.28 4.28 0 0 1 15.54 3h-3.09v12.4a2.59 2.59 0 1 1-2.59-2.59c.27 0 .53.04.77.12V9.77a5.7 5.7 0 0 0-.77-.05 5.68 5.68 0 1 0 5.68 5.68V9.01a7.35 7.35 0 0 0 4.3 1.38V7.3a4.28 4.28 0 0 1-3.24-1.48Z" />
  </svg>
);

const Facebook = ({ size }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden>
    <path d="M22 12a10 10 0 1 0-11.56 9.88v-6.99H7.9V12h2.54V9.8c0-2.5 1.49-3.89 3.78-3.89 1.09 0 2.24.2 2.24.2v2.46h-1.26c-1.24 0-1.63.77-1.63 1.56V12h2.78l-.44 2.89h-2.34v6.99A10 10 0 0 0 22 12Z" />
  </svg>
);

const ICONS = { tiktok: TikTok, facebook: Facebook, telegram: Bot, gemini: Sparkles };
const COLORS = { tiktok: "var(--tiktok)", facebook: "var(--facebook)", telegram: "var(--telegram)", gemini: "var(--gemini)" };

export default function PlatformIcon({ platform, size = 16, colored = true }) {
  const Icon = ICONS[platform] || Sparkles;
  return (
    <span style={{ color: colored ? COLORS[platform] : undefined, display: "inline-flex" }}>
      <Icon size={size} />
    </span>
  );
}
