import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-gray-950 text-gray-100">
      <Sidebar />
      <TopBar />
      <main className="ml-16 lg:ml-56 pt-14">
        <div className="p-6">{children}</div>
      </main>
    </div>
  );
}
