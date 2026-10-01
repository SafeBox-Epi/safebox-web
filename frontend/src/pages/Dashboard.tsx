import { ArrowRight, RefreshCw } from 'lucide-react'
import { Card } from '../components/ui/card'
import { Button } from '../components/ui/button'
import { StatusBadge } from '../components/StatusBadge'
import { useLoad } from '../hooks/useLoad'
import { dateTime, timeAgo } from '../services/api'
import type { Device, Inspection, Summary } from '../types'

export function Dashboard({ navigate }: { navigate: (path: string) => void }) {
  const summary = useLoad<Summary>('/dashboard/summary')
  const inspections = useLoad<Inspection[]>('/inspections')
  const devices = useLoad<Device[]>('/devices')
  const stats = summary.data
  const complete = (stats?.compliant ?? 0) + (stats?.non_compliant ?? 0)

  function refresh() { summary.reload(); inspections.reload(); devices.reload() }

  return <div className="space-y-7">
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div><h1 className="text-2xl font-bold tracking-tight">Visão geral</h1><p className="mt-1 text-sm text-muted">Inspeções de EPI e estações SafeBox registradas no sistema.</p></div>
      <Button variant="outline" onClick={refresh}><RefreshCw size={16} /> Atualizar dados</Button>
    </div>
    {(summary.error || inspections.error || devices.error) && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{summary.error || inspections.error || devices.error}</p>}
    <Card className="overflow-hidden">
      <div className="grid gap-8 p-6 md:grid-cols-[260px_minmax(0,1fr)] md:p-8">
        <div><p className="text-sm font-semibold text-muted">Taxa de conformidade</p><p className="mt-2 text-5xl font-bold tracking-tight tabular-nums text-ink">{stats ? `${stats.compliance_rate}%` : '—'}</p><p className="mt-2 text-xs text-muted">{complete} inspeções concluídas</p></div>
        <div className="flex flex-col justify-center"><div className="flex justify-between gap-4 text-sm"><span className="font-semibold text-emerald-800">Conformes · {stats?.compliant ?? '—'}</span><span className="font-semibold text-amber-800">Não conformes · {stats?.non_compliant ?? '—'}</span></div><div role="img" aria-label={`${stats?.compliant ?? 0} conformes de ${complete} inspeções concluídas`} className="mt-3 flex h-3 overflow-hidden rounded-sm bg-amber-200"><div className="bg-emerald-700" style={{ width: `${stats?.compliance_rate ?? 0}%` }} /></div><p className="mt-3 text-xs text-muted">A taxa considera apenas inspeções concluídas.</p></div>
      </div>
      <div className="grid grid-cols-2 border-t border-line bg-[#fafcfb] sm:grid-cols-4"><div className="border-r border-line px-6 py-5"><p className="text-xs text-muted">Inspeções totais</p><p className="mt-1 text-xl font-bold tabular-nums">{stats?.total_inspections ?? '—'}</p></div><div className="border-r border-line px-6 py-5"><p className="text-xs text-muted">Conformes</p><p className="mt-1 text-xl font-bold tabular-nums">{stats?.compliant ?? '—'}</p></div><div className="border-r border-line px-6 py-5"><p className="text-xs text-muted">Não conformes</p><p className="mt-1 text-xl font-bold tabular-nums">{stats?.non_compliant ?? '—'}</p></div><div className="px-6 py-5"><p className="text-xs text-muted">Estações online</p><p className="mt-1 text-xl font-bold tabular-nums">{stats?.devices_online ?? '—'}<span className="ml-2 text-sm font-normal text-muted">/ {(stats?.devices_online ?? 0) + (stats?.devices_offline ?? 0)}</span></p></div></div>
    </Card>
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_310px]">
      <section className="min-w-0"><div className="mb-3 flex items-center justify-between gap-3"><h2 className="font-semibold">Últimas inspeções</h2><button onClick={() => navigate('/inspections')} className="inline-flex items-center gap-1 text-sm font-semibold text-brand hover:underline">Ver histórico <ArrowRight size={15} /></button></div><Card className="overflow-x-auto"><table className="data-table w-full min-w-[580px] text-left text-sm"><thead><tr><th className="px-5 py-3">Colaborador</th><th className="px-5 py-3">Dispositivo</th><th className="px-5 py-3">Recebida em</th><th className="px-5 py-3">Resultado</th></tr></thead><tbody>{inspections.data?.slice(0, 8).map(item => <tr key={item.id}><td className="px-5 py-3.5 font-semibold">{item.employee.name}<span className="ml-2 text-xs font-normal text-muted">#{item.id}</span></td><td className="px-5 py-3.5 font-mono text-xs">{item.device.device_id}</td><td className="whitespace-nowrap px-5 py-3.5 text-muted">{dateTime(item.timestamp)}</td><td className="px-5 py-3.5"><StatusBadge status={item.status} /></td></tr>)}{!inspections.loading && !inspections.data?.length && <tr><td colSpan={4} className="px-5 py-10 text-center text-muted">Nenhuma inspeção registrada. Use a área de desenvolvimento para testar o fluxo.</td></tr>}</tbody></table></Card></section>
      <section className="min-w-0"><div className="mb-3 flex items-center justify-between gap-3"><h2 className="font-semibold">Estações</h2><button onClick={() => navigate('/devices')} className="inline-flex items-center gap-1 text-sm font-semibold text-brand hover:underline">Ver todas <ArrowRight size={15} /></button></div><Card className="divide-y divide-line">{devices.data?.slice(0, 6).map(device => <div key={device.id} className="flex items-center justify-between gap-3 px-5 py-4"><div className="min-w-0"><p className="truncate text-sm font-semibold">{device.name}</p><p className="mt-1 font-mono text-xs text-muted">{device.device_id} · {timeAgo(device.last_seen)}</p></div><StatusBadge status={device.status} /></div>)}{!devices.loading && !devices.data?.length && <p className="p-5 text-sm text-muted">Nenhuma estação registrou heartbeat.</p>}</Card></section>
    </div>
  </div>
}
