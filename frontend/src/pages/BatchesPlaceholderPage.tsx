import { Link } from 'react-router-dom';
import { CalendarClock, CheckCircle2, Flame, PackageCheck, ShoppingCart, Thermometer } from 'lucide-react';

const STAGES = [
  { icon: CalendarClock, title: '1. Brew Schedule', desc: 'Calendar & queue of planned brews with vessel availability.' },
  { icon: ShoppingCart, title: '2. Convert & Vendor Orders', desc: 'Map recipes to stock, substitute hops/malts, and build MoreBeer / Williams / Great Fermentations order lists.' },
  { icon: PackageCheck, title: '3. Prep / Pull Sheet', desc: 'Location-grouped mobile weigh-and-pull checklist with atomic inventory deduction.' },
  { icon: Flame, title: '4. Live Brew Day Guide', desc: 'Strike/sparge water, mash & mash-out temps, hop timers, and Screen Wake Lock.' },
  { icon: Thermometer, title: '5. Fermentation Tracker', desc: 'Assign Fermenter ID, start date, temperature schedule, and gravity readings.' },
  { icon: CheckCircle2, title: '6. Serving & Kegging', desc: 'Assign Keg ID, kegged date, final ABV, and mark kicked to release kegs.' },
];

export function BatchesPlaceholderPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Batches</h1>
        <p className="text-sm text-slate-400">Scheduled for Phase 2 — Database schema & vessel registry already active</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
        {STAGES.map((s) => {
          const Icon = s.icon;
          return (
            <div key={s.title} className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-2">
              <div className="w-9 h-9 rounded-xl bg-amber-500/15 text-amber-400 flex items-center justify-center">
                <Icon className="w-5 h-5" />
              </div>
              <h2 className="font-semibold text-sm">{s.title}</h2>
              <p className="text-xs text-slate-400">{s.desc}</p>
            </div>
          );
        })}
      </div>

      <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="text-sm text-slate-300">
          Prepare for Phase 2 by importing your Brewfather & AHA recipes and logging your on-hand Inventory locations & supplier links.
        </div>
        <div className="flex gap-2 shrink-0">
          <Link to="/library" className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-sm font-medium">Library</Link>
          <Link to="/inventory" className="px-4 py-2 rounded-xl bg-amber-500 text-slate-950 text-sm font-semibold">Inventory</Link>
        </div>
      </div>
    </div>
  );
}
