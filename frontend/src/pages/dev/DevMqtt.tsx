import { useState, type FormEvent } from 'react'
import { RefreshCw } from 'lucide-react'
import { StatusBadge } from '../../components/StatusBadge'
import { Button } from '../../components/ui/button'
import { Card } from '../../components/ui/card'
import { Dialog } from '../../components/ui/dialog'
import { Input } from '../../components/ui/input'
import { Textarea } from '../../components/ui/textarea'
import { useLoad } from '../../hooks/useLoad'
import { api, dateTime, json, timeAgo } from '../../services/api'
import type { DevMqttMessage, DevMqttStatus } from '../../types'

function formatPayload(payload: string) {
  try { return JSON.stringify(JSON.parse(payload), null, 2) }
  catch { return payload }
}

export function DevMqtt() {
  const status = useLoad<DevMqttStatus>('/dev/mqtt/status', 2000)
  const messages = useLoad<DevMqttMessage[]>('/dev/mqtt/messages', 2000)
  const [selected, setSelected] = useState<DevMqttMessage | null>(null)
  const [topic, setTopic] = useState('safebox/safebox-01/test')
  const [payload, setPayload] = useState('{\n  "message": "teste"\n}')
  const [feedback, setFeedback] = useState('')
  const [error, setError] = useState('')
  const [publishing, setPublishing] = useState(false)

  async function publish(event: FormEvent) {
    event.preventDefault()
    setPublishing(true); setFeedback(''); setError('')
    try {
      await api('/dev/mqtt/publish', { method: 'POST', body: json({ topic, payload }) })
      setFeedback('Mensagem publicada com sucesso.')
      messages.reload()
    } catch (err) { setError((err as Error).message) }
    finally { setPublishing(false) }
  }

  return <div className="space-y-7">
    <div className="flex flex-wrap items-end justify-between gap-4"><div><h1 className="text-2xl font-bold tracking-tight">MQTT</h1><p className="mt-1 text-sm text-muted">Mensagens do tópico safebox/# recebidas pelo monitor do backend.</p></div><Button variant="outline" onClick={() => { status.reload(); messages.reload() }}><RefreshCw size={16} /> Atualizar</Button></div>
    {(status.error || messages.error) && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{status.error || messages.error}</p>}
    <Card className="p-5"><div className="flex flex-wrap items-center justify-between gap-4"><div><h2 className="font-semibold">Broker MQTT</h2><p className="mt-1 font-mono text-xs text-muted">{status.data?.host ?? '—'}:{status.data?.port ?? '—'}</p></div><StatusBadge status={status.data?.connected ? 'online' : 'offline'} /></div><div className="mt-5 grid gap-4 border-t border-line pt-4 text-sm sm:grid-cols-3"><div><p className="text-muted">Última conexão</p><p className="mt-1 font-semibold">{dateTime(status.data?.last_connection ?? null)}</p></div><div><p className="text-muted">Última mensagem</p><p className="mt-1 font-semibold">{timeAgo(status.data?.last_message ?? null)}</p></div><div><p className="text-muted">Mensagens no buffer</p><p className="mt-1 font-semibold">{status.data?.message_count ?? '—'}</p></div></div></Card>
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
      <section className="min-w-0"><div className="mb-3 flex items-center justify-between"><h2 className="font-semibold">Mensagens recebidas</h2><span className="text-xs text-muted">Atualização a cada 2 s</span></div><Card className="overflow-x-auto"><table className="data-table w-full min-w-[520px] text-left text-sm"><thead><tr><th className="px-4 py-3">Horário</th><th className="px-4 py-3">Tópico</th><th className="px-4 py-3">Payload</th></tr></thead><tbody>{messages.data?.map(message => <tr key={message.id}><td className="whitespace-nowrap px-4 py-3 text-muted">{dateTime(message.timestamp)}</td><td className="px-4 py-3"><button onClick={() => setSelected(message)} className="text-left font-mono text-xs font-semibold text-brand hover:underline">{message.topic}</button></td><td className="max-w-[280px] truncate px-4 py-3 font-mono text-xs text-muted">{message.payload}</td></tr>)}{!messages.loading && !messages.data?.length && <tr><td colSpan={3} className="px-5 py-10 text-center text-muted">Aguardando mensagens em safebox/#.</td></tr>}</tbody></table></Card></section>
      <section><h2 className="mb-3 font-semibold">Publicar mensagem</h2><Card className="p-5"><form onSubmit={publish} className="space-y-4"><label className="block text-sm font-semibold">Tópico<Input className="mt-1.5 font-mono text-xs" value={topic} onChange={event => setTopic(event.target.value)} required /></label><label className="block text-sm font-semibold">Payload<Textarea className="mt-1.5 min-h-36 font-mono text-xs" value={payload} onChange={event => setPayload(event.target.value)} /></label><Button type="submit" disabled={publishing}>{publishing ? 'Publicando...' : 'Publicar'}</Button>{feedback && <p role="status" className="text-sm text-emerald-800">{feedback}</p>}{error && <p role="alert" className="text-sm text-red-800">{error}</p>}</form></Card></section>
    </div>
    <Dialog open={!!selected} onOpenChange={open => { if (!open) setSelected(null) }} title="Mensagem MQTT" wide>
      {selected && <div className="space-y-4 text-sm"><div><p className="text-xs text-muted">Tópico</p><p className="mt-1 break-all font-mono font-semibold">{selected.topic}</p></div><div><p className="text-xs text-muted">Horário</p><p className="mt-1 font-semibold">{dateTime(selected.timestamp)}</p></div><div><p className="mb-2 text-xs text-muted">Payload</p><pre className="max-h-[50vh] overflow-auto rounded-md bg-navy p-4 text-xs leading-relaxed text-white">{formatPayload(selected.payload)}</pre></div></div>}
    </Dialog>
  </div>
}
