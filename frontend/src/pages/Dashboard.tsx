import { Activity, ArrowRight, CheckCircle2, Cpu, ShieldAlert, TrendingUp } from 'lucide-react'
import { Card } from '../components/ui/card'
import { StatusBadge } from '../components/StatusBadge'
import { useLoad } from '../hooks/useLoad'
import { dateTime } from '../services/api'
import type { Inspection, Summary } from '../types'

export function Dashboard({ navigate }: { navigate: (page: string) => void }) {
  const summary = useLoad<Summary>('/dashboard/summary')
  const inspections = useLoad<Inspection[]>('/inspections')
  const stats = summary.data
  const cards = [
    { label: 'Total de inspeções', value: stats?.total_inspections ?? '—', icon: Activity, color: 'text-blue-600', bg: 'bg-blue-50' },
    { label: 'Conformes', value: stats?.compliant ?? '—', icon: CheckCircle2, color: 'text-emerald-600', bg: 'bg-emerald-50' },
    { label: 'Não conformes', value: stats?.non_compliant ?? '—', icon: ShieldAlert, color: 'text-amber-600', bg: 'bg-amber-50' },
    { label: 'Taxa de conformidade', value: stats ? `${stats.compliance_rate}%` : '—', icon: TrendingUp, color: 'text-brand', bg: 'bg-teal-50' },
  ]
  return <div className="space-y-7">
    <div><p className="text-xs font-bold uppercase tracking-[.18em] text-brand">Visão geral</p><h1 className="mt-1 text-2xl font-extrabold sm:text-3xl">Dashboard</h1><p className="mt-1 text-sm text-muted">Acompanhe a segurança da operação em um só lugar.</p></div>
    {(summary.error || inspections.error) && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{summary.error || inspections.error}</p>}
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{cards.map(({ label, value, icon: Icon, color, bg }) => <Card key={label} className="p-5"><div className="mb-6 flex items-center justify-between"><span className="text-sm font-medium text-muted">{label}</span><span className={`rounded-xl p-2.5 ${bg} ${color}`}><Icon size={20}/></span></div><p className="font-[Manrope] text-3xl font-extrabold text-ink">{value}</p></Card>)}</div>
    <div className="grid gap-5 lg:grid-cols-[1fr_280px]">
      <Card className="overflow-hidden"><div className="flex items-center justify-between border-b border-line px-6 py-5"><div><h2 className="font-bold">Inspeções recentes</h2><p className="mt-1 text-xs text-muted">Últimas verificações realizadas</p></div><button onClick={() => navigate('inspections')} className="flex items-center gap-1 text-sm font-semibold text-brand hover:underline">Ver todas <ArrowRight size={15}/></button></div>
        <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted"><tr><th className="px-6 py-3">Colaborador</th><th className="px-6 py-3">Data</th><th className="px-6 py-3">Dispositivo</th><th className="px-6 py-3">Status</th></tr></thead><tbody className="divide-y divide-line">{inspections.data?.slice(0, 6).map(item => <tr key={item.id} className="hover:bg-slate-50"><td className="px-6 py-4 font-medium">{item.employee.name}</td><td className="whitespace-nowrap px-6 py-4 text-muted">{dateTime(item.timestamp)}</td><td className="px-6 py-4 text-muted">{item.device.device_id}</td><td className="px-6 py-4"><StatusBadge status={item.status}/></td></tr>)}{!inspections.loading && !inspections.data?.length && <tr><td colSpan={4} className="px-6 py-10 text-center text-muted">Nenhuma inspeção registrada.</td></tr>}</tbody></table></div>
      </Card>
      <Card className="p-6"><div className="mb-6 flex items-center gap-3"><span className="rounded-xl bg-teal-50 p-2.5 text-brand"><Cpu size={21}/></span><div><h2 className="font-bold">Dispositivos</h2><p className="text-xs text-muted">Estado atual da rede</p></div></div><div className="space-y-4"><div className="flex items-center justify-between border-b border-line pb-4"><span className="text-sm text-muted">Online</span><span className="text-xl font-bold text-emerald-700">{stats?.devices_online ?? '—'}</span></div><div className="flex items-center justify-between"><span className="text-sm text-muted">Offline</span><span className="text-xl font-bold text-slate-500">{stats?.devices_offline ?? '—'}</span></div></div><button onClick={() => navigate('devices')} className="mt-9 flex items-center gap-1 text-sm font-semibold text-brand hover:underline">Ver dispositivos <ArrowRight size={15}/></button></Card>
    </div>
  </div>
}
