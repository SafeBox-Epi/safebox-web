import { Cpu, RefreshCw } from 'lucide-react'
import { Button } from '../components/ui/button'
import { Card } from '../components/ui/card'
import { StatusBadge } from '../components/StatusBadge'
import { useLoad } from '../hooks/useLoad'
import { dateTime } from '../services/api'
import type { Device } from '../types'

export function Devices() {
  const records = useLoad<Device[]>('/devices')
  return <div className="space-y-6"><div className="flex flex-wrap items-end justify-between gap-4"><div><p className="text-xs font-bold uppercase tracking-[.18em] text-brand">Estações</p><h1 className="mt-1 text-2xl font-extrabold sm:text-3xl">Dispositivos</h1><p className="mt-1 text-sm text-muted">Estações SafeBox registradas pelo heartbeat.</p></div><Button variant="outline" onClick={records.reload}><RefreshCw size={16}/> Atualizar</Button></div>{records.error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{records.error}</p>}<div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{records.data?.map(device => <Card key={device.id} className="p-5"><div className="flex items-start justify-between"><span className="rounded-xl bg-teal-50 p-3 text-brand"><Cpu size={23}/></span><StatusBadge status={device.status}/></div><h2 className="mt-5 text-lg font-bold">{device.name}</h2><p className="mt-1 font-mono text-xs text-muted">{device.device_id}</p><div className="mt-5 border-t border-line pt-4 text-sm"><span className="text-muted">Último heartbeat</span><p className="mt-1 font-semibold">{dateTime(device.last_seen)}</p></div></Card>)}{!records.loading && !records.data?.length && <Card className="p-10 text-center text-muted">Nenhum dispositivo registrado.</Card>}</div></div>
}
