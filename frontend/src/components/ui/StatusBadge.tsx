const STYLE_MAP: Record<string, string> = {
  published: "bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/30",
  approved: "bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/30",
  confirmed: "bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/30",
  ongoing: "bg-[#3B82F6]/15 text-[#3B82F6] border-[#3B82F6]/30",
  pending_approval: "bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/30",
  pending_verification: "bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/30",
  offered: "bg-[#FF7A18]/15 text-[#FF9F43] border-[#FF7A18]/30",
  waitlisted: "bg-[#FF7A18]/15 text-[#FF9F43] border-[#FF7A18]/30",
  waiting: "bg-[#FF7A18]/15 text-[#FF9F43] border-[#FF7A18]/30",
  cancelled: "bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/30",
  rejected: "bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/30",
  expired: "bg-[#71717A]/20 text-[#A1A1AA] border-[#2A2A2A]",
  draft: "bg-[#71717A]/20 text-[#A1A1AA] border-[#2A2A2A]",
};

export function StatusBadge({ status }: { status: string }) {
  const cls = STYLE_MAP[status] || "bg-[#71717A]/20 text-[#A1A1AA] border-[#2A2A2A]";
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-semibold border capitalize ${cls}`}>
      {status.replace(/_/g, " ")}
    </span>
  );
}
