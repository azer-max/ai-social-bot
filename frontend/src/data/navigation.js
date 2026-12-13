import {
  Bot,
  BrainCircuit,
  FileText,
  Images,
  LayoutDashboard,
  ListChecks,
  Music2,
  ScrollText,
  Send,
  Settings,
  Share2,
} from "lucide-react";

export const NAVIGATION = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/jobs", label: "Jobs", icon: ListChecks },
  { to: "/media", label: "Media", icon: Images },
  { to: "/music", label: "Music", icon: Music2 },
  { to: "/ai", label: "AI", icon: BrainCircuit },
  { to: "/prompts", label: "Prompts", icon: FileText },
  { to: "/publishing", label: "Publishing", icon: Send },
  { to: "/social-accounts", label: "Social Accounts", icon: Share2 },
  { to: "/telegram", label: "Telegram", icon: Bot },
  { to: "/logs", label: "Logs", icon: ScrollText },
  { to: "/settings", label: "Settings", icon: Settings },
];
