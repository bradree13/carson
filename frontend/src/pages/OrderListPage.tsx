import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  CheckCircle2,
  ExternalLink,
  PackageCheck,
  RefreshCw,
  ShoppingCart,
  Trash2,
  Truck,
  X,
} from 'lucide-react';
import { api, getLocalDateIso, type OrderItem } from '../api/client';
import { BatchesSubNav, formatBatchCode } from '../components/BatchesSubNav';
import { DEFAULT_UNITS, formatQuantity, gToLb, gToOz, lbToG, ozToG } from '../lib/units';

export function OrderListPage() {
  const qc = useQueryClient();
  const todayLocal = getLocalDateIso();
  const [showReceived, setShowReceived] = useState(true);
  const [receivingItem, setReceivingItem] = useState<OrderItem | null>(null);
  const [receiveAmountInput, setReceiveAmountInput] = useState('');
  const [receiveLocation, setReceiveLocation] = useState('');
  const [receiveNotes, setReceiveNotes] = useState('');
  const [toast, setToast] = useState<{ kind: 'ok' | 'err'; msg: string } | null>(null);

  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings });
  const prefs = settings?.units ?? DEFAULT_UNITS;

  const { data: orders, isLoading } = useQuery({
    queryKey: ['orders', showReceived],
    queryFn: () => api.listOrders(showReceived),
  });
  const { data: schedule } = useQuery({
    queryKey: ['schedule', todayLocal],
    queryFn: () => api.getSchedule(todayLocal),
  });

  const refreshMutation = useMutation({
    mutationFn: () => api.generateScheduleOrders(todayLocal),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['orders'] });
      setToast({ kind: 'ok', msg: 'Order list refreshed from saved Current Brew Schedule.' });
    },
    onError: (err: any) => setToast({ kind: 'err', msg: err?.message || 'Failed to refresh orders.' }),
  });

  const patchMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: any }) => api.patchOrderItem(id, payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['orders'] });
    },
    onError: (err: any) => setToast({ kind: 'err', msg: err?.message || 'Failed to update order item.' }),
  });

  const receiveMutation = useMutation({
    mutationFn: ({ id, quantity_received, location_text, notes }: any) =>
      api.receiveOrderItem(id, { quantity_received, location_text, notes }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['orders'] });
      qc.invalidateQueries({ queryKey: ['inventory'] });
      qc.invalidateQueries({ queryKey: ['schedule'] });
      qc.invalidateQueries({ queryKey: ['batches'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setReceivingItem(null);
      setToast({ kind: 'ok', msg: 'Stock received into Inventory and ledger updated.' });
    },
    onError: (err: any) => setToast({ kind: 'err', msg: err?.message || 'Failed to receive order.' }),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteOrderItem(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['orders'] });
    },
  });

  const openReceiveModal = (item: OrderItem) => {
    setReceivingItem(item);
    setReceiveLocation('');
    setReceiveNotes('');
    if (item.unit_kind === 'count') {
      setReceiveAmountInput(String(Number(item.quantity_to_order.toFixed(2))));
    } else if (item.unit_kind === 'mass_g') {
      if (prefs.unit_system === 'metric') {
        setReceiveAmountInput(String(Number(item.quantity_to_order.toFixed(1))));
      } else if (item.category === 'hop') {
        setReceiveAmountInput(String(Number(gToOz(item.quantity_to_order).toFixed(2))));
      } else {
        setReceiveAmountInput(String(Number(gToLb(item.quantity_to_order).toFixed(2))));
      }
    } else {
      setReceiveAmountInput(String(Number(item.quantity_to_order.toFixed(1))));
    }
  };

  const receiveUnitLabel = (item: OrderItem) => {
    if (item.unit_kind === 'count') return item.category === 'yeast' ? 'packs' : 'units';
    if (item.unit_kind === 'volume_ml') return 'mL';
    if (prefs.unit_system === 'metric') return 'g';
    return item.category === 'hop' ? 'oz' : 'lb';
  };

  const handleConfirmReceive = () => {
    if (!receivingItem) return;
    const raw = parseFloat(receiveAmountInput);
    if (!Number.isFinite(raw) || raw <= 0) {
      setToast({ kind: 'err', msg: 'Enter a positive received quantity.' });
      return;
    }
    let canonical = raw;
    if (receivingItem.unit_kind === 'mass_g' && prefs.unit_system !== 'metric') {
      canonical = receivingItem.category === 'hop' ? ozToG(raw) : lbToG(raw);
    }
    receiveMutation.mutate({
      id: receivingItem.id,
      quantity_received: canonical,
      location_text: receiveLocation,
      notes: receiveNotes,
    });
  };

  const groups = orders?.groups ?? [];

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Supplier Order List</h1>
          <p className="text-sm text-slate-400">
            Grouped by Approved Vendor priority. Click any ingredient to open its Supplier Product Page directly.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex items-center gap-2 px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={showReceived}
              onChange={(e) => setShowReceived(e.target.checked)}
              className="rounded accent-amber-500"
            />
            Show received
          </label>
          <button
            type="button"
            onClick={() => refreshMutation.mutate()}
            disabled={refreshMutation.isPending}
            className="inline-flex items-center gap-2 px-4 py-2.5 min-h-[44px] rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold"
          >
            <RefreshCw className={`w-4 h-4 ${refreshMutation.isPending ? 'animate-spin' : ''}`} />
            Sync from Brew Schedule
          </button>
        </div>
      </div>

      <BatchesSubNav
        shortageCount={schedule?.shortage_count}
        pendingOrdersCount={orders ? orders.needed_count + orders.ordered_count : 0}
      />

      {toast && (
        <div
          className={`rounded-xl px-4 py-3 text-sm flex items-center justify-between border ${
            toast.kind === 'ok'
              ? 'bg-emerald-950/50 border-emerald-500/40 text-emerald-200'
              : 'bg-red-950/50 border-red-500/40 text-red-200'
          }`}
        >
          <span>{toast.msg}</span>
          <button type="button" onClick={() => setToast(null)} className="p-1">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Order Status Counters */}
      {orders && (
        <div className="grid grid-cols-3 gap-3">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-3.5">
            <div className="text-xs uppercase text-slate-400">Needed</div>
            <div className="text-2xl font-bold text-red-400 mt-1">{orders.needed_count}</div>
          </div>
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-3.5">
            <div className="text-xs uppercase text-slate-400">Ordered (In Transit)</div>
            <div className="text-2xl font-bold text-amber-300 mt-1">{orders.ordered_count}</div>
          </div>
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-3.5">
            <div className="text-xs uppercase text-slate-400">Received</div>
            <div className="text-2xl font-bold text-emerald-400 mt-1">{orders.received_count}</div>
          </div>
        </div>
      )}

      {isLoading ? (
        <div className="text-center py-12 text-slate-400">Loading order list…</div>
      ) : groups.length === 0 ? (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center space-y-3">
          <ShoppingCart className="w-8 h-8 text-slate-600 mx-auto" />
          <div className="font-medium text-slate-200">No items on the supplier order list.</div>
          <p className="text-sm text-slate-400 max-w-md mx-auto">
            Add batches to your{' '}
            <Link to="/batches/schedule" className="text-amber-400 hover:underline">
              Brew Schedule
            </Link>
            , save the schedule, and click <strong>Generate Order List</strong> to pull all shortages grouped by vendor.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {groups.map((grp) => (
            <section
              key={grp.vendor_id ?? grp.supplier_name}
              className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden"
            >
              <div className="px-4 py-3.5 bg-slate-950/60 border-b border-slate-800 flex items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <span className="font-semibold text-base text-slate-100">{grp.supplier_name}</span>
                  <span className="text-xs px-2 py-0.5 rounded-full bg-slate-800 text-slate-300">
                    {grp.items.length} item{grp.items.length === 1 ? '' : 's'}
                  </span>
                </div>
                {grp.website_url && (
                  <a
                    href={grp.website_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-xs text-amber-400 hover:underline inline-flex items-center gap-1"
                  >
                    Visit Store <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                )}
              </div>

              <div className="divide-y divide-slate-800/80">
                {grp.items.map((item) => {
                  const productHref = item.supplier_url || item.fallback_search_url;
                  const isReceived = item.status === 'received';
                  const isOrdered = item.status === 'ordered';
                  return (
                    <div
                      key={item.id}
                      className={`p-4 flex flex-col md:flex-row md:items-center justify-between gap-3 ${
                        isReceived ? 'opacity-65 bg-slate-950/30' : ''
                      }`}
                    >
                      <div className="min-w-0 flex-1 space-y-1">
                        <div className="flex items-center gap-2 flex-wrap">
                          <a
                            href={productHref}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="font-semibold text-sm text-amber-300 hover:text-amber-200 hover:underline inline-flex items-center gap-1.5"
                            title={item.supplier_url ? 'Open supplier product page' : 'Search supplier catalog'}
                          >
                            {item.ingredient_name}
                            <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                          </a>
                          <span
                            className={`text-[11px] px-2 py-0.5 rounded-full font-semibold border ${
                              isReceived
                                ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                                : isOrdered
                                ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                                : 'bg-red-500/20 text-red-300 border-red-500/40'
                            }`}
                          >
                            {item.status}
                          </span>
                          {!item.supplier_url && (
                            <span className="text-[10px] text-slate-400">(opens vendor search)</span>
                          )}
                        </div>
                        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-400">
                          <span className="font-mono text-slate-200 font-medium">
                            Need: {formatQuantity(item.quantity_to_order, item.unit_kind, item.category, prefs)}
                          </span>
                          <span className="capitalize">{item.category}</span>
                          {item.source_batches.length > 0 && (
                            <span className="flex items-center gap-1 flex-wrap">
                              For:
                              {item.source_batches.map((sb) => (
                                <Link
                                  key={sb.id}
                                  to={`/batches/${sb.id}?tab=prep`}
                                  className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-200 hover:text-amber-300 font-mono text-[11px]"
                                >
                                  {formatBatchCode(sb.batch_number)}
                                </Link>
                              ))}
                            </span>
                          )}
                        </div>
                      </div>

                      {/* Actions */}
                      <div className="flex flex-wrap items-center gap-2 shrink-0">
                        {item.status === 'needed' && (
                          <button
                            type="button"
                            onClick={() => patchMutation.mutate({ id: item.id, payload: { status: 'ordered' } })}
                            disabled={patchMutation.isPending}
                            className="inline-flex items-center gap-1.5 px-3 py-2 min-h-[42px] rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-medium text-amber-300"
                          >
                            <Truck className="w-4 h-4" />
                            Mark Ordered
                          </button>
                        )}
                        {!isReceived && (
                          <button
                            type="button"
                            onClick={() => openReceiveModal(item)}
                            className="inline-flex items-center gap-1.5 px-3.5 py-2 min-h-[42px] rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-semibold"
                          >
                            <PackageCheck className="w-4 h-4" />
                            Receive to Inventory
                          </button>
                        )}
                        {isReceived && (
                          <span className="inline-flex items-center gap-1 text-xs text-emerald-400 font-medium px-2">
                            <CheckCircle2 className="w-4 h-4" /> In Stock
                          </span>
                        )}
                        <button
                          type="button"
                          onClick={() => deleteMutation.mutate(item.id)}
                          title="Remove from order list"
                          className="p-2 min-h-[42px] min-w-[42px] rounded-xl bg-slate-950 hover:bg-red-950/50 border border-slate-800 text-slate-400 hover:text-red-300 flex items-center justify-center"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          ))}
        </div>
      )}

      {/* Receive to Inventory Modal */}
      {receivingItem && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl w-full max-w-md p-5 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between">
              <h2 className="font-bold text-lg text-slate-100">Receive into Inventory</h2>
              <button
                type="button"
                onClick={() => setReceivingItem(null)}
                className="p-1.5 rounded-lg hover:bg-slate-800 text-slate-400"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="text-sm text-slate-300">
              <div className="font-semibold text-amber-300">{receivingItem.ingredient_name}</div>
              <div className="text-xs text-slate-400 mt-0.5">
                Supplier: {receivingItem.supplier_name} · Needed:{' '}
                {formatQuantity(receivingItem.quantity_to_order, receivingItem.unit_kind, receivingItem.category, prefs)}
              </div>
            </div>

            <div className="space-y-3">
              <div>
                <label className="block text-xs uppercase text-slate-400 mb-1">
                  Quantity Received ({receiveUnitLabel(receivingItem)})
                </label>
                <input
                  type="number"
                  step="any"
                  min="0"
                  value={receiveAmountInput}
                  onChange={(e) => setReceiveAmountInput(e.target.value)}
                  className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100"
                />
              </div>
              {!receivingItem.inventory_item_id && (
                <div>
                  <label className="block text-xs uppercase text-slate-400 mb-1">
                    Storage Location (creates new Inventory SKU)
                  </label>
                  <input
                    type="text"
                    value={receiveLocation}
                    onChange={(e) => setReceiveLocation(e.target.value)}
                    placeholder="e.g. Grain Bin #2, Hop Freezer"
                    className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100"
                  />
                </div>
              )}
              <div>
                <label className="block text-xs uppercase text-slate-400 mb-1">Notes (optional)</label>
                <input
                  type="text"
                  value={receiveNotes}
                  onChange={(e) => setReceiveNotes(e.target.value)}
                  placeholder="Order #, lot code, etc."
                  className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-100"
                />
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setReceivingItem(null)}
                className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmReceive}
                disabled={receiveMutation.isPending}
                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-sm font-semibold"
              >
                <PackageCheck className="w-4 h-4" />
                {receiveMutation.isPending ? 'Receiving…' : 'Confirm & Add to Stock'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
