const styles: Record<string, string> = {
  compliant: 'text-emerald-800', non_compliant: 'text-amber-800',
  pending: 'text-slate-600', processing: 'text-blue-800',
  error: 'text-red-800', online: 'text-emerald-800', offline: 'text-slate-600',
}
const dots: Record<string, string> = {
  compliant: 'bg-emerald-600', non_compliant: 'bg-amber-600',
  pending: 'bg-slate-400', processing: 'bg-blue-600',
  error: 'bg-red-600', online: 'bg-emerald-600', offline: 'bg-slate-400',
}
const labels: Record<string, string> = { compliant: 'Conforme', non_compliant: 'Não conforme', pending: 'Pendente', processing: 'Processando', error: 'Erro', online: 'Online', offline: 'Offline' }
export function StatusBadge({ status }: { status: string }) {
  return <span className={`inline-flex items-center gap-2 whitespace-nowrap text-xs font-semibold ${styles[status] || styles.pending}`}><span className={`h-1.5 w-1.5 rounded-full ${dots[status] || dots.pending}`} aria-hidden="true" />{labels[status] || status}</span>
}
