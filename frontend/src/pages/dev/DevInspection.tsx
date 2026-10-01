import { useEffect, useState, type FormEvent } from 'react'
import { AuthenticatedImage } from '../../components/AuthenticatedImage'
import { StatusBadge } from '../../components/StatusBadge'
import { Button } from '../../components/ui/button'
import { Card } from '../../components/ui/card'
import { Input } from '../../components/ui/input'
import { useLoad } from '../../hooks/useLoad'
import { api, json } from '../../services/api'
import type { Device, Employee, Inspection } from '../../types'

export function DevInspection() {
  const devices = useLoad<Device[]>('/devices')
  const employees = useLoad<Employee[]>('/employees')
  const [deviceId, setDeviceId] = useState('')
  const [nfcId, setNfcId] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState('')
  const [result, setResult] = useState<Inspection | null>(null)
  const [elapsedMs, setElapsedMs] = useState<number | null>(null)
  const [pendingId, setPendingId] = useState<number | null>(null)
  const [step, setStep] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => { if (!deviceId && devices.data?.length) setDeviceId(devices.data[0].device_id) }, [deviceId, devices.data])
  useEffect(() => { if (!nfcId && employees.data?.length) setNfcId(employees.data[0].nfc_id) }, [nfcId, employees.data])
  useEffect(() => {
    if (!file) { setPreview(''); return }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  async function run(event: FormEvent) {
    event.preventDefault()
    if (!file || file.type !== 'image/jpeg') { setError('Selecione uma imagem JPEG.'); return }
    setBusy(true); setError(''); setResult(null); setElapsedMs(null)
    const started = performance.now()
    let inspectionId = pendingId
    try {
      if (!inspectionId) {
        setStep('Criando inspeção...')
        const created = await api<{ inspection_id: number }>('/inspections', {
          method: 'POST', body: json({ device_id: deviceId, nfc_id: nfcId.trim() }),
        })
        inspectionId = created.inspection_id
        setPendingId(inspectionId)
      }
      setStep('Enviando JPEG e aguardando análise...')
      const processed = await api<Inspection>(`/inspections/${inspectionId}/image`, {
        method: 'POST', headers: { 'Content-Type': 'image/jpeg' }, body: file,
      })
      setResult(processed)
      setPendingId(null)
      setElapsedMs(Math.round(performance.now() - started))
      setStep('')
    } catch (err) {
      setError((err as Error).message)
      setStep('')
      if (inspectionId) {
        const current = await api<Inspection>(`/inspections/${inspectionId}`).catch(() => null)
        if (current && current.status !== 'pending') setPendingId(null)
      }
    } finally { setBusy(false) }
  }

  return <div className="space-y-7">
    <div><h1 className="text-2xl font-bold tracking-tight">Testar inspeção</h1><p className="mt-1 text-sm text-muted">Execute pelo navegador as mesmas etapas HTTP usadas pelo ESP32.</p></div>
    {(devices.error || employees.error) && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{devices.error || employees.error}</p>}
    <div className="grid gap-6 lg:grid-cols-[360px_minmax(0,1fr)]">
      <Card className="h-fit p-5"><form onSubmit={run} className="space-y-5">
        <label className="block text-sm font-semibold">Dispositivo<select value={deviceId} onChange={event => { setDeviceId(event.target.value); setPendingId(null) }} required className="mt-1.5 w-full rounded-md border border-line bg-white px-3.5 py-2.5 text-sm"><option value="">Selecione</option>{devices.data?.map(device => <option key={device.id} value={device.device_id}>{device.name} ({device.device_id})</option>)}</select></label>
        <label className="block text-sm font-semibold">Colaborador / NFC<Input list="known-nfc" className="mt-1.5" value={nfcId} onChange={event => { setNfcId(event.target.value); setPendingId(null) }} required /></label><datalist id="known-nfc">{employees.data?.map(employee => <option key={employee.id} value={employee.nfc_id}>{employee.name}</option>)}</datalist>
        <label className="block text-sm font-semibold">Imagem JPEG<Input type="file" accept="image/jpeg,.jpg,.jpeg" className="mt-1.5" onChange={event => setFile(event.target.files?.[0] ?? null)} required /></label>
        {file && <p className="text-xs text-muted">{file.name} · {(file.size / 1024).toFixed(1)} KB</p>}
        <Button type="submit" disabled={busy || !deviceId || !nfcId || !file} className="w-full">{busy ? 'Executando...' : 'Executar inspeção'}</Button>
        {step && <p role="status" className="text-sm text-brand">{step}</p>}
        {pendingId && !busy && <p className="text-xs text-muted">Inspeção #{pendingId} pendente. Uma nova tentativa reutilizará esse ID.</p>}
        {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{error}</p>}
        {!devices.loading && !devices.data?.length && <p className="text-xs text-muted">Nenhum dispositivo cadastrado. Envie um heartbeat pelo ESP ou simulador.</p>}
      </form></Card>
      <div className="space-y-5">
        {result ? <><Card className="p-5"><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs text-muted">Inspeção #{result.id}</p><h2 className="mt-1 text-lg font-semibold">{result.employee.name}</h2><p className="text-sm text-muted">{result.employee.role} · {result.employee.sector}</p></div><StatusBadge status={result.status} /></div><div className="mt-5 grid gap-4 border-t border-line pt-5 sm:grid-cols-3"><div><p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">EPIs exigidos</p>{result.required_ppe.map(item => <p key={item} className="py-0.5 text-sm">✓ {item}</p>)}</div><div><p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Detectados</p>{result.detected_ppe.length ? result.detected_ppe.map(item => <p key={item} className="py-0.5 text-sm">✓ {item}</p>) : <p className="text-sm text-muted">Nenhum</p>}</div><div><p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Ausentes</p>{result.missing_ppe.length ? result.missing_ppe.map(item => <p key={item} className="py-0.5 text-sm text-amber-800">✗ {item}</p>) : <p className="text-sm text-muted">Nenhum</p>}</div></div><p className="mt-5 border-t border-line pt-4 text-sm text-muted">Tempo total: <strong className="text-ink">{elapsedMs} ms</strong> · Processamento: <strong className="text-ink">{result.processing_time_ms ?? '—'} ms</strong></p></Card>
          <div className="grid gap-4 sm:grid-cols-2"><div><p className="mb-2 text-sm font-semibold">Imagem original</p>{preview && <img src={preview} alt="Imagem enviada nesta inspeção" className="h-64 w-full rounded-md border border-line bg-white object-contain" />}</div><div><p className="mb-2 text-sm font-semibold">Imagem processada</p>{result.annotated_image_url ? <AuthenticatedImage url={`/dev/images/${result.id}/annotated`} alt="Resultado anotado da inspeção" className="h-64 w-full rounded-md border border-line bg-white object-contain" /> : <div className="flex h-64 items-center justify-center rounded-md border border-line bg-white text-sm text-muted">Sem imagem anotada</div>}</div></div></>
          : <Card className="flex min-h-64 items-center justify-center p-8 text-center text-sm text-muted">O resultado aparecerá aqui após a inspeção.</Card>}
      </div>
    </div>
  </div>
}
