const styles: Record<string, string> = {
  compliant: 'bg-emerald-50 text-emerald-700', non_compliant: 'bg-amber-50 text-amber-700',
  pending: 'bg-slate-100 text-slate-600', processing: 'bg-blue-50 text-blue-700',
  error: 'bg-red-50 text-red-700', online: 'bg-emerald-50 text-emerald-700', offline: 'bg-slate-100 text-slate-600',
}
const labels: Record<string, string> = { compliant: 'Conforme', non_compliant: 'Não conforme', pending: 'Pendente', processing: 'Processando', error: 'Erro', online: 'Online', offline: 'Offline' }
export function StatusBadge({ status }: { status: string }) {
  return <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${styles[status] || styles.pending}`}>{labels[status] || status}</span>
}
