export const ppeNames: Record<string, string> = { helmet: 'Capacete', vest: 'Colete', glasses: 'Óculos', gloves: 'Luvas', boots: 'Botas', mask: 'Máscara' }
export function PPEChips({ items, missing = false }: { items: string[]; missing?: boolean }) {
  if (!items.length) return <span className="text-sm text-muted">—</span>
  return <div className="flex flex-wrap gap-1.5">{items.map(item => <span key={item} className={`rounded border px-2 py-0.5 text-xs font-medium ${missing ? 'border-amber-300 bg-amber-50 text-amber-800' : 'border-line bg-white text-ink'}`}>{ppeNames[item] || item}</span>)}</div>
}
