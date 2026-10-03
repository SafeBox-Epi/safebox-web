import { CameraPreview } from '../components/CameraPreview'
import { RefreshCw } from 'lucide-react'
import { Button } from '../components/ui/button'
import { Card } from '../components/ui/card'
import { StatusBadge } from '../components/StatusBadge'
import { useLoad } from '../hooks/useLoad'
import { dateTime, timeAgo } from '../services/api'
import type { Device } from '../types'

export function Devices() {
  const records = useLoad<Device[]>('/devices', 5000)
  return <div className="space-y-6">
    <div className="flex flex-wrap items-end justify-between gap-4"><div><h1 className="text-2xl font-bold tracking-tight">Dispositivos</h1><p className="mt-1 text-sm text-muted">Estações registradas pelo heartbeat do ESP32.</p></div><Button variant="outline" onClick={records.reload}><RefreshCw size={16} /> Atualizar</Button></div>
    {records.error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{records.error}</p>}
    {records.data?.filter(device => device.preview_supported).map(device => <CameraPreview key={device.device_id} device={device} />)}
    <Card className="overflow-x-auto"><table className="data-table w-full min-w-[620px] text-left text-sm"><thead><tr><th className="px-5 py-4">Estação</th><th className="px-5 py-4">Device ID</th><th className="px-5 py-4">Status</th><th className="px-5 py-4">Último heartbeat</th></tr></thead><tbody>{records.data?.map(device => <tr key={device.id}><td className="px-5 py-4 font-semibold">{device.name}</td><td className="px-5 py-4 font-mono text-xs">{device.device_id}</td><td className="px-5 py-4"><StatusBadge status={device.status} /></td><td className="px-5 py-4"><span className="font-semibold">{timeAgo(device.last_seen)}</span><span className="ml-2 text-xs text-muted">{dateTime(device.last_seen)}</span></td></tr>)}{!records.loading && !records.data?.length && <tr><td colSpan={4} className="px-5 py-10 text-center text-muted">Nenhuma estação registrou heartbeat.</td></tr>}</tbody></table></Card>
  </div>
}
