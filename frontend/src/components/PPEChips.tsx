export const ppeNames: Record<string, string> = { helmet: 'Capacete', vest: 'Colete', glasses: 'Óculos', gloves: 'Luvas', boots: 'Botas', mask: 'Máscara' }
export function PPEChips({ items, missing = false }: { items: string[]; missing?: boolean }) {
  if (!items.length) return <span className="text-sm text-muted">—</span>
  return <div className="flex flex-wrap gap-1.5">{items.map(item => <span key={item} className={`rounded-md px-2 py-1 text-xs font-medium ${missing ? 'bg-amber-50 text-amber-700' : 'bg-slate-100 text-slate-600'}`}>{ppeNames[item] || item}</span>)}</div>
}
