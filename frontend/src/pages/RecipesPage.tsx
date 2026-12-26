import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { CheckCircle2, AlertCircle, Plus, Search } from 'lucide-react';
import { api } from '../api/client';
import { RecipeLogo } from '../components/RecipeLogo';
import { DEFAULT_UNITS, formatVolume } from '../lib/units';

export function RecipesPage() {
  const [q, setQ] = useState('');
  const [status, setStatus] = useState('all');

  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });
  const prefs = settings?.units ?? DEFAULT_UNITS;

  const { data: recipes = [], isLoading } = useQuery({
    queryKey: ['recipes', q, status],
    queryFn: () => api.listRecipes({ q, status }),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">My Recipes</h1>
          <p className="text-sm text-slate-400">
            Selected recipes tailored to your brewhouse and ready to schedule
          </p>
        </div>
        <Link
          to="/recipes/new"
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-sm min-h-11"
        >
          <Plus className="w-4 h-4" />
          New Recipe
        </Link>
      </div>

      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search selected recipes…"
            className="w-full pl-10 pr-4 py-2.5 bg-slate-900 border border-slate-800 rounded-xl text-sm focus:outline-none focus:border-amber-500"
          />
        </div>
        <div className="flex gap-1.5 overflow-x-auto pb-1">
          {['all', 'active', 'house_regular', 'seasonal', 'archived'].map((st) => (
            <button
              key={st}
              onClick={() => setStatus(st)}
              className={`px-3.5 py-2 rounded-xl text-xs font-semibold capitalize shrink-0 ${
                status === st
                  ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                  : 'bg-slate-900 text-slate-400 border border-slate-800 hover:text-slate-200'
              }`}
            >
              {st.replace('_', ' ')}
            </button>
          ))}
        </div>
      </div>

      {isLoading ? (
        <div className="text-slate-400 py-12 text-center">Loading recipes…</div>
      ) : recipes.length === 0 ? (
        <div className="bg-slate-900 border border-dashed border-slate-700 rounded-2xl p-10 text-center space-y-3">
          <p className="text-slate-300 font-medium">No recipes selected to brew yet.</p>
          <p className="text-sm text-slate-400 max-w-md mx-auto">
            Promote any recipe from your <Link to="/library" className="text-amber-400 underline">Recipe Library</Link> or create one from scratch.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
          {recipes.map((r) => {
            const sr = r.stock_readiness;
            return (
              <Link
                key={r.id}
                to={`/recipes/${r.id}`}
                className="bg-slate-900 border border-slate-800 hover:border-amber-500/40 rounded-2xl p-4 transition-colors flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-start gap-3">
                    <RecipeLogo logoUrl={r.logo_url} name={r.name} srm={r.color_srm} size="md" />
                    <div className="min-w-0 flex-1">
                      <div className="font-semibold text-slate-100 truncate">{r.name}</div>
                      <div className="text-xs text-slate-400 truncate flex items-center gap-1.5">
                        {r.recipe_spec.bjcp_style?.code && (
                          <span className="text-[10px] font-mono font-semibold px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 shrink-0">
                            {r.recipe_spec.bjcp_style.code}
                          </span>
                        )}
                        <span className="truncate">
                          {r.recipe_spec.bjcp_style?.name || r.style_name || 'Custom Style'} · {formatVolume(r.batch_size_ml, prefs)}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="mt-3 grid grid-cols-4 gap-1.5 text-center bg-slate-950/70 rounded-xl p-2 font-mono text-xs">
                    <div><div className="text-[10px] text-slate-500">OG</div>{r.og.toFixed(3)}</div>
                    <div><div className="text-[10px] text-slate-500">ABV</div>{r.abv_pct.toFixed(1)}%</div>
                    <div><div className="text-[10px] text-slate-500">IBU</div>{r.ibu.toFixed(0)}</div>
                    <div><div className="text-[10px] text-slate-500">SRM</div>{r.color_srm.toFixed(0)}</div>
                  </div>
                </div>

                {sr && sr.total_count > 0 && (
                  <div className="mt-3 pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs">
                    {sr.status === 'in_stock' ? (
                      <span className="inline-flex items-center gap-1 text-emerald-400 font-medium">
                        <CheckCircle2 className="w-3.5 h-3.5" /> All {sr.total_count} ingredients in stock
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-amber-300 font-medium">
                        <AlertCircle className="w-3.5 h-3.5" /> {sr.matched_count}/{sr.total_count} in stock
                      </span>
                    )}
                    <span className="text-slate-500 capitalize">{r.status.replace('_', ' ')}</span>
                  </div>
                )}
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}
