export const JOB_STATUS = {
  RECEIVED: { label: "Received", tone: "neutral" },
  QUEUED: { label: "Queued", tone: "info" },
  DOWNLOADING: { label: "Downloading", tone: "progress" },
  ANALYZING: { label: "Analyzing", tone: "progress" },
  PROCESSING_IMAGES: { label: "Processing images", tone: "progress" },
  WAITING_FOR_AI_BATCH: { label: "Waiting for AI batch", tone: "info" },
  IMAGES_READY: { label: "Images ready", tone: "success" },
  GENERATING_COPY: { label: "Writing copy", tone: "progress" },
  SELECTING_MUSIC: { label: "Selecting music", tone: "progress" },
  RENDERING_VIDEO: { label: "Rendering video", tone: "progress" },
  READY_FOR_REVIEW: { label: "Ready", tone: "success" },
  PUBLISHING: { label: "Publishing", tone: "progress" },
  PUBLISHED: { label: "Published", tone: "brand" },
  PARTIALLY_PUBLISHED: { label: "Partially published", tone: "warning" },
  FAILED: { label: "Failed", tone: "danger" },
  CANCELLED: { label: "Cancelled", tone: "neutral" },
};

export const ACTIVE_STATUSES = new Set([
  "QUEUED",
  "DOWNLOADING",
  "ANALYZING",
  "PROCESSING_IMAGES",
  "WAITING_FOR_AI_BATCH",
  "GENERATING_COPY",
  "SELECTING_MUSIC",
  "RENDERING_VIDEO",
  "PUBLISHING",
]);

export const PUBLICATION_STATUS = {
  PENDING: { label: "Pending", tone: "neutral" },
  PUBLISHING: { label: "Publishing", tone: "progress" },
  PROCESSING: { label: "Processing", tone: "progress" },
  PUBLISHED: { label: "Published", tone: "success" },
  DRAFT_SENT: { label: "Sent to inbox", tone: "success" },
  FAILED: { label: "Failed", tone: "danger" },
};

export const ACCOUNT_STATUS = {
  CONNECTED: { label: "Connected", tone: "success" },
  NOT_CONNECTED: { label: "Not connected", tone: "neutral" },
  NOT_CONFIGURED: { label: "Not configured", tone: "neutral" },
  EXPIRED: { label: "Expired", tone: "warning" },
  ERROR: { label: "Error", tone: "danger" },
  PERMISSION_ERROR: { label: "Permission error", tone: "danger" },
  TOKEN_EXPIRED: { label: "Token expired", tone: "warning" },
  MOCK: { label: "Mock mode", tone: "warning" },
};

export const LOG_LEVEL = {
  DEBUG: { label: "DEBUG", tone: "neutral" },
  INFO: { label: "INFO", tone: "info" },
  SUCCESS: { label: "SUCCESS", tone: "success" },
  WARNING: { label: "WARNING", tone: "warning" },
  ERROR: { label: "ERROR", tone: "danger" },
};

export const STEP_LABELS = {
  TELEGRAM_RECEIVED: "Telegram Received",
  DOWNLOAD: "Images Downloaded",
  ANALYZE: "AI Analysis",
  PROCESS_IMAGES: "Images Processed",
  GENERATE_COPY: "Caption Generated",
  SELECT_MUSIC: "Music Selected",
  RENDER_VIDEO: "Video Rendered",
  READY_FOR_REVIEW: "Ready for Review",
  PUBLISH_TIKTOK: "TikTok",
  PUBLISH_FACEBOOK: "Facebook",
};

export const PLATFORMS = [
  { id: "tiktok", label: "TikTok", color: "var(--tiktok)" },
  { id: "facebook", label: "Facebook", color: "var(--facebook)" },
];

export function metaFor(map, value) {
  return map[value] || { label: value || "—", tone: "neutral" };
}
