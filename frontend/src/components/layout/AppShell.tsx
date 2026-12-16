import { useState } from "react";
import { LogOut, Menu } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { Sidebar } from "./Sidebar";

export function AppShell({ title, children }: { title: string; children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="min-h-screen flex bg-[#090909] text-[#F5F5F5]">
      <Sidebar
        collapsed={collapsed}
        onToggle={() => setCollapsed((c) => !c)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-16 sticky top-0 z-20 bg-[#101010]/90 backdrop-blur-md border-b border-[#2A2A2A] px-4 lg:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg border border-[#2A2A2A] text-[#A1A1AA] hover:text-white"
              aria-label="Open menu"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="text-sm">
              <span className="text-[#71717A]">EventSync</span>
              <span className="mx-2 text-[#71717A]">/</span>
              <span className="font-semibold text-white">{title}</span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {user && (
              <div className="flex items-center gap-2.5 px-3 py-1.5 rounded-full bg-[#171717] border border-[#2A2A2A] text-xs">
                <span className="font-semibold text-white">{user.full_name}</span>
                <span className="px-2 py-0.5 rounded-full bg-[#FF7A18]/15 text-[#FF9F43] border border-[#FF7A18]/30 capitalize">
                  {user.primary_role.replace("_", " ")}
                </span>
              </div>
            )}
            <button
              type="button"
              onClick={logout}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#1E1E1E] hover:bg-[#2A2A2A] border border-[#2A2A2A] text-xs font-medium text-[#A1A1AA] hover:text-white transition"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>Logout</span>
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-[1440px] w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
