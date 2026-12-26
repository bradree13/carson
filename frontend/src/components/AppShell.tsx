import { ReactNode } from 'react';
import { NavLink } from 'react-router-dom';
import {
  Beer,
  BookOpen,
  CalendarClock,
  FlaskConical,
  LayoutDashboard,
  MessageSquare,
  Package,
  Settings,
  Wrench,
} from 'lucide-react';

const PRIMARY_NAV = [
  { to: '/', label: 'Home', desktopLabel: 'Dashboard', icon: LayoutDashboard },
  { to: '/batches', label: 'Batches', desktopLabel: 'Batches', icon: CalendarClock },
  { to: '/recipes', label: 'Recipes', desktopLabel: 'My Recipes', icon: FlaskConical },
  { to: '/inventory', label: 'Inventory', desktopLabel: 'Inventory', icon: Package },
  { to: '/library', label: 'Library', desktopLabel: 'Recipe Library', icon: BookOpen },
];

const SECONDARY_NAV = [
  { to: '/equipment', label: 'Equipment & Vessels', icon: Wrench },
  { to: '/settings', label: 'Settings', icon: Settings },
  { to: '/ask-carson', label: 'Ask Carson', icon: MessageSquare },
];

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen bg-transparent text-malt-100 flex flex-col lg:flex-row">
      {/* Desktop / Tablet Left Sidebar */}
      <aside className="hidden md:flex md:w-20 lg:w-64 flex-col bg-malt-900 border-r border-malt-800 shadow-[4px_0_16px_rgba(24,12,5,0.35)] shrink-0 sticky top-0 h-screen z-10">
        <div className="h-16 flex items-center gap-3 px-4 lg:px-5 border-b border-malt-800">
          <div className="w-9 h-9 rounded-xl bg-amber-500/20 border border-amber-500/40 flex items-center justify-center text-amber-400 shrink-0">
            <Beer className="w-5 h-5" />
          </div>
          <div className="hidden lg:block leading-tight">
            <div className="font-bold tracking-tight text-malt-100">Carson</div>
            <div className="text-xs text-amber-400/90 font-medium">Big Trees Brewing</div>
          </div>
        </div>

        <nav className="flex-1 p-2 lg:p-3 space-y-1 overflow-y-auto">
          {PRIMARY_NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === '/'}
                className={({ isActive }) =>
                  `flex items-center justify-center lg:justify-start gap-3 px-3 py-3 rounded-xl text-sm font-medium transition-colors ${
                    isActive
                      ? 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                      : 'text-malt-400 hover:bg-malt-800/80 hover:text-malt-100'
                  }`
                }
                title={item.desktopLabel}
              >
                <Icon className="w-5 h-5 shrink-0" />
                <span className="hidden lg:inline">{item.desktopLabel}</span>
              </NavLink>
            );
          })}

          <div className="my-4 border-t border-malt-800" />

          {SECONDARY_NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `flex items-center justify-center lg:justify-start gap-3 px-3 py-3 rounded-xl text-sm font-medium transition-colors ${
                    isActive
                      ? 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                      : 'text-malt-400 hover:bg-malt-800/80 hover:text-malt-100'
                  }`
                }
                title={item.label}
              >
                <Icon className="w-5 h-5 shrink-0" />
                <span className="hidden lg:inline">{item.label}</span>
              </NavLink>
            );
          })}
        </nav>
      </aside>

      {/* Mobile Top Header */}
      <header className="md:hidden sticky top-0 z-30 h-14 bg-malt-900/95 backdrop-blur border-b border-malt-800 px-4 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-amber-500/20 border border-amber-500/40 flex items-center justify-center text-amber-400">
            <Beer className="w-4 h-4" />
          </div>
          <div className="leading-tight">
            <div className="font-bold text-sm text-malt-100">Carson</div>
            <div className="text-[11px] text-amber-400">Big Trees Brewing</div>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <NavLink
            to="/equipment"
            className={({ isActive }) =>
              `p-2.5 rounded-lg ${isActive ? 'text-amber-400 bg-amber-500/10' : 'text-malt-400'}`
            }
            aria-label="Equipment & Vessels"
          >
            <Wrench className="w-5 h-5" />
          </NavLink>
          <NavLink
            to="/settings"
            className={({ isActive }) =>
              `p-2.5 rounded-lg ${isActive ? 'text-amber-400 bg-amber-500/10' : 'text-malt-400'}`
            }
            aria-label="Settings"
          >
            <Settings className="w-5 h-5" />
          </NavLink>
          <NavLink
            to="/ask-carson"
            className={({ isActive }) =>
              `p-2.5 rounded-lg ${isActive ? 'text-amber-400 bg-amber-500/10' : 'text-malt-400'}`
            }
            aria-label="Ask Carson"
            title="Ask Carson"
          >
            <MessageSquare className="w-5 h-5" />
          </NavLink>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="flex-1 min-w-0 pb-24 md:pb-8 ale-workspace-bg">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-5 lg:py-7">
          {children}
        </div>
      </main>

      {/* Mobile Fixed Bottom 5-Tab Navigation Bar */}
      <nav className="md:hidden fixed bottom-0 inset-x-0 z-30 bg-malt-900/95 backdrop-blur border-t border-malt-800 safe-pb">
        <div className="grid grid-cols-5 h-16">
          {PRIMARY_NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === '/'}
                className={({ isActive }) =>
                  `flex flex-col items-center justify-center gap-1 text-[11px] font-medium transition-colors ${
                    isActive ? 'text-amber-400' : 'text-malt-400'
                  }`
                }
              >
                <Icon className="w-5 h-5" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
