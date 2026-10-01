import { useEffect, useState } from 'react'
import { Eye, RefreshCw } from 'lucide-react'
import { Card } from '../components/ui/card'
import { Button } from '../components/ui/button'
import { Dialog } from '../components/ui/dialog'
import { PPEChips } from '../components/PPEChips'
import { StatusBadge } from '../components/StatusBadge'
import { useLoad } from '../hooks/useLoad'
import { dateTime, getToken } from '../services/api'
import type { Device, Employee, Inspection } from '../types'

function AnnotatedImage({ url }: { url: string }) {
  const [src, setSrc] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    let objectUrl = ''
    fetch(url, { headers: { Authorization: `Bearer ${getToken()}` } }).then(async response => {
      if (!response.ok) throw new Error('Imagem indisponível ou expirada.')
      objectUrl = URL.createObjectURL(await response.blob())
      if (active) setSrc(objectUrl)
    }).catch(err => { if (active) setError(err.message) })
    return () => { active = false; if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [url])
  return src ? <img src={src} alt="Imagem anotada da inspeção" className="max-h-80 w-full rounded-lg object-contain bg-slate-100"/> : <p className="text-sm text-muted">{error || 'Carregando imagem...'}</p>
}

export function Inspections() {
  const [status, setStatus] = useState('')
  const [employee, setEmployee] = useState('')
  const [device, setDevice] = useState('')
  const [selected, setSelected] = useState<Inspection | null>(null)
  const query = new URLSearchParams()
  if (status) query.set('status', status)
  if (employee) query.set('employee_id', employee)
  if (device) query.set('device_id', device)
  const records = useLoad<Inspection[]>(`/inspections?${query}`)
  const employees = useLoad<Employee[]>('/employees')
  const devices = useLoad<Device[]>('/devices')
  const selectClass = 'rounded-lg border border-line bg-white px-3 py-2.5 text-sm text-ink'
  return <div className="space-y-6">
    <div className="flex flex-wrap items-end justify-between gap-4"><div><p className="text-xs font-bold uppercase tracking-[.18em] text-brand">Histórico</p><h1 className="mt-1 text-2xl font-extrabold sm:text-3xl">Inspeções</h1><p className="mt-1 text-sm text-muted">Consulte os resultados e as detecções de cada verificação.</p></div><Button variant="outline" onClick={records.reload}><RefreshCw size={16}/> Atualizar</Button></div>
    <Card className="p-4"><div className="flex flex-wrap gap-3"><select aria-label="Filtrar por status" className={selectClass} value={status} onChange={e => setStatus(e.target.value)}><option value="">Todos os status</option>{['compliant', 'non_compliant', 'pending', 'processing', 'error'].map(s => <option key={s} value={s}>{({ compliant: 'Conforme', non_compliant: 'Não conforme', pending: 'Pendente', processing: 'Processando', error: 'Erro' } as Record<string,string>)[s]}</option>)}</select><select aria-label="Filtrar por colaborador" className={selectClass} value={employee} onChange={e => setEmployee(e.target.value)}><option value="">Todos os colaboradores</option>{employees.data?.map(e => <option key={e.id} value={e.id}>{e.name}</option>)}</select><select aria-label="Filtrar por dispositivo" className={selectClass} value={device} onChange={e => setDevice(e.target.value)}><option value="">Todos os dispositivos</option>{devices.data?.map(d => <option key={d.id} value={d.device_id}>{d.name}</option>)}</select></div></Card>
    {records.error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{records.error}</p>}
    <Card className="overflow-x-auto"><table className="w-full min-w-[900px] text-left text-sm"><thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted"><tr>{['Data e hora','Colaborador','Dispositivo','EPIs exigidos','EPIs detectados','Status',''].map(h => <th key={h} className="px-5 py-4">{h}</th>)}</tr></thead><tbody className="divide-y divide-line">{records.data?.map(item => <tr key={item.id} className="hover:bg-slate-50"><td className="whitespace-nowrap px-5 py-4 text-muted">{dateTime(item.timestamp)}</td><td className="px-5 py-4 font-semibold">{item.employee.name}</td><td className="px-5 py-4 text-muted">{item.device.device_id}</td><td className="px-5 py-4"><PPEChips items={item.required_ppe}/></td><td className="px-5 py-4"><PPEChips items={item.detected_ppe}/></td><td className="px-5 py-4"><StatusBadge status={item.status}/></td><td className="px-5 py-4"><button aria-label={`Detalhes da inspeção ${item.id}`} onClick={() => setSelected(item)} className="rounded-lg p-2 text-brand hover:bg-teal-50"><Eye size={18}/></button></td></tr>)}{!records.loading && !records.data?.length && <tr><td colSpan={7} className="px-6 py-12 text-center text-muted">Nenhuma inspeção encontrada.</td></tr>}</tbody></table></Card>
    <Dialog open={!!selected} onOpenChange={open => { if (!open) setSelected(null) }} title={`Inspeção #${selected?.id || ''}`}>
      {selected && <div className="space-y-5 text-sm"><div className="flex items-center justify-between rounded-xl bg-slate-50 p-4"><div><p className="font-bold">{selected.employee.name}</p><p className="text-muted">{dateTime(selected.timestamp)} · {selected.device.device_id}</p></div><StatusBadge status={selected.status}/></div><div className="grid grid-cols-2 gap-4"><div><span className="text-xs font-semibold uppercase text-muted">NFC</span><p className="mt-1">{selected.employee.nfc_id}</p></div><div><span className="text-xs font-semibold uppercase text-muted">Função / setor</span><p className="mt-1">{selected.employee.role} / {selected.employee.sector}</p></div></div><div className="grid gap-4 sm:grid-cols-3"><div><p className="mb-2 font-semibold">Exigidos</p><PPEChips items={selected.required_ppe}/></div><div><p className="mb-2 font-semibold">Encontrados</p><PPEChips items={selected.detected_ppe}/></div><div><p className="mb-2 font-semibold">Ausentes</p><PPEChips items={selected.missing_ppe} missing/></div></div>{selected.detections.length > 0 && <div><p className="mb-2 font-semibold">Detecções</p><div className="divide-y divide-line rounded-lg border border-line">{selected.detections.map((d, i) => <div key={i} className="flex justify-between gap-3 p-2.5"><span>{d.label} · {(d.confidence * 100).toFixed(0)}%</span><span className="font-mono text-xs text-muted">[{d.bbox.join(', ')}]</span></div>)}</div></div>}{selected.error && <p className="rounded-lg bg-red-50 p-3 text-red-700">{selected.error}</p>}{selected.annotated_image_url && <div><p className="mb-2 font-semibold">Imagem anotada</p><AnnotatedImage url={selected.annotated_image_url}/></div>}<p className="text-xs text-muted">Tempo de processamento: {selected.processing_time_ms ?? '—'} ms</p></div>}
    </Dialog>
  </div>
}
