import { ArrowRight, RefreshCw } from 'lucide-react'
import { Button } from '../../components/ui/button'
import { Card } from '../../components/ui/card'
import { StatusBadge } from '../../components/StatusBadge'
import { useLoad } from '../../hooks/useLoad'
import { dateTime, timeAgo } from '../../services/api'
import type { DevOverviewData } from '../../types'

export function DevOverview({ navigate }: { navigate: (path: string) => void }) {
  const { data, error, reload } = useLoad<DevOverviewData>('/dev/overview', 5000)

  return <div className="space-y-7">
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div><h1 className="text-2xl font-bold tracking-tight">Desenvolvimento</h1><p className="mt-1 text-sm text-muted">Estado da integração com o ESP32 e dos serviços locais.</p></div>
      <Button variant="outline" onClick={reload}><RefreshCw size={16} /> Atualizar</Button>
    </div>
    {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{error}</p>}
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <Card className="p-5"><p className="mb-4 text-sm text-muted">Backend</p><StatusBadge status={data?.backend_online ? 'online' : 'offline'} /></Card>
      <Card className="p-5"><p className="mb-4 text-sm text-muted">Banco SQLite</p><span className="text-sm font-semibold">{data?.database_ok ? '● OK' : '● Indisponível'}</span></Card>
      <Card className="p-5"><p className="mb-4 text-sm text-muted">MQTT</p><StatusBadge status={data?.mqtt.connected ? 'online' : 'offline'} /><p className="mt-2 text-xs text-muted">{data?.mqtt.host}:{data?.mqtt.port}</p></Card>
      <Card className="p-5"><p className="mb-4 text-sm text-muted">Vision Provider</p><p className="break-all text-sm font-semibold">{data?.vision_provider ?? '—'}</p></Card>
    </div>
    <div className="grid gap-5 lg:grid-cols-2">
      <Card className="p-5"><h2 className="mb-5 font-semibold">Atividade recente</h2><dl className="divide-y divide-line text-sm">
        <div className="flex justify-between gap-4 py-3"><dt className="text-muted">ESP conectados</dt><dd className="font-semibold">{data?.devices_online ?? '—'}</dd></div>
        <div className="flex justify-between gap-4 py-3"><dt className="text-muted">Último dispositivo ativo</dt><dd className="text-right font-semibold">{data?.last_device ? `${data.last_device.device_id} · ${timeAgo(data.last_device.last_seen)}` : 'Nenhum'}</dd></div>
        <div className="flex justify-between gap-4 py-3"><dt className="text-muted">Última inspeção</dt><dd className="text-right">{data?.last_inspection ? <><span className="mr-2 font-semibold">#{data.last_inspection.id}</span><StatusBadge status={data.last_inspection.status} /></> : 'Nenhuma'}</dd></div>
        <div className="flex justify-between gap-4 py-3"><dt className="text-muted">Última imagem</dt><dd className="font-semibold">{timeAgo(data?.last_image ?? null)}</dd></div>
        <div className="flex justify-between gap-4 py-3"><dt className="text-muted">Última mensagem MQTT</dt><dd className="font-semibold">{timeAgo(data?.mqtt.last_message ?? null)}</dd></div>
      </dl></Card>
      <Card className="p-5"><h2 className="mb-5 font-semibold">Buffer de diagnóstico</h2><dl className="divide-y divide-line text-sm">
        <div className="flex justify-between gap-4 py-3"><dt className="text-muted">Imagens temporárias</dt><dd className="font-semibold">{data?.image_count ?? '—'}</dd></div>
        <div className="flex justify-between gap-4 py-3"><dt className="text-muted">Mensagens MQTT</dt><dd className="font-semibold">{data?.mqtt_message_count ?? '—'}</dd></div>
        <div className="flex justify-between gap-4 py-3"><dt className="text-muted">Última conexão MQTT</dt><dd className="font-semibold">{dateTime(data?.mqtt.last_connection ?? null)}</dd></div>
      </dl><div className="mt-6 flex flex-wrap gap-4 border-t border-line pt-5"><button onClick={() => navigate('/dev/images')} className="inline-flex items-center gap-1 text-sm font-semibold text-brand hover:underline">Ver imagens <ArrowRight size={15} /></button><button onClick={() => navigate('/dev/mqtt')} className="inline-flex items-center gap-1 text-sm font-semibold text-brand hover:underline">Ver mensagens <ArrowRight size={15} /></button></div></Card>
    </div>
  </div>
}
