import { useEffect, useState, type DragEvent } from 'react'
import { RefreshCw, Trash2, Upload } from 'lucide-react'
import { AuthenticatedImage } from '../../components/AuthenticatedImage'
import { PPEChips } from '../../components/PPEChips'
import { StatusBadge } from '../../components/StatusBadge'
import { Button } from '../../components/ui/button'
import { Card } from '../../components/ui/card'
import { Dialog } from '../../components/ui/dialog'
import { useLoad } from '../../hooks/useLoad'
import { api, dateTime, timeAgo } from '../../services/api'
import type { DebugImage, DebugImageDetails, VisionAnalysis } from '../../types'

export function DevImages() {
  const records = useLoad<DebugImage[]>('/dev/images', 5000)
  const [details, setDetails] = useState<DebugImageDetails | null>(null)
  const [detailError, setDetailError] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState('')
  const [analysis, setAnalysis] = useState<VisionAnalysis | null>(null)
  const [analyzeError, setAnalyzeError] = useState('')
  const [busy, setBusy] = useState(false)
  const [dragging, setDragging] = useState(false)

  useEffect(() => {
    if (!file) { setPreview(''); return }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  function chooseFile(next: File | null) {
    setAnalysis(null)
    setAnalyzeError('')
    if (next && next.type !== 'image/jpeg') {
      setFile(null)
      setAnalyzeError('Selecione um arquivo JPEG.')
      return
    }
    setFile(next)
  }

  function drop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault()
    setDragging(false)
    chooseFile(event.dataTransfer.files[0] ?? null)
  }

  async function openDetails(id: string) {
    setDetailError('')
    try { setDetails(await api<DebugImageDetails>(`/dev/images/${id}/details`)) }
    catch (err) { setDetailError((err as Error).message) }
  }

  async function clear() {
    if (!window.confirm('Limpar todas as imagens temporárias de desenvolvimento?')) return
    try { await api('/dev/images', { method: 'DELETE' }); setDetails(null); records.reload() }
    catch (err) { setDetailError((err as Error).message) }
  }

  async function analyze() {
    if (!file) return
    setBusy(true)
    setAnalyzeError('')
    try {
      const result = await api<VisionAnalysis>('/dev/vision/analyze', {
        method: 'POST', headers: { 'Content-Type': 'image/jpeg' }, body: file,
      })
      setAnalysis(result)
    } catch (err) { setAnalyzeError((err as Error).message) }
    finally { setBusy(false) }
  }

  return <div className="space-y-8">
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div><h1 className="text-2xl font-bold tracking-tight">Imagens recebidas</h1><p className="mt-1 text-sm text-muted">JPEGs enviados pela API do ESP, mantidos temporariamente para diagnóstico.</p></div>
      <div className="flex gap-2"><Button variant="outline" onClick={records.reload}><RefreshCw size={16} /> Atualizar</Button><Button variant="danger" onClick={clear} disabled={!records.data?.length}><Trash2 size={16} /> Limpar</Button></div>
    </div>
    {(records.error || detailError) && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{records.error || detailError}</p>}
    {records.data?.length ? <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{records.data.map(image =>
      <Card key={image.id} className="overflow-hidden">
        <AuthenticatedImage url={`/dev/images/${image.id}`} alt={`Imagem da inspeção ${image.inspection_id}`} className="h-48 w-full object-cover" />
        <div className="space-y-3 p-4"><div className="flex items-start justify-between gap-3"><div><p className="font-semibold">{image.device_id}</p><p className="text-xs text-muted">Inspeção #{image.inspection_id} · {image.employee}</p></div><StatusBadge status={image.status} /></div>
          <p className="text-xs text-muted">{image.width} × {image.height} px · {(image.size_bytes / 1024).toFixed(1)} KB · {timeAgo(image.received_at)}</p>
          <p className="text-xs text-muted">Processamento: {image.processing_time_ms ?? '—'} ms</p>
          <button onClick={() => openDetails(image.id)} className="text-sm font-semibold text-brand hover:underline">Ver detalhes</button>
        </div>
      </Card>)}</div>
      : !records.loading && <Card className="p-8 text-sm text-muted">Nenhuma imagem recebida ainda. Envie uma inspeção pelo ESP ou pela página <strong>Testar inspeção</strong>.</Card>}

    <section className="border-t border-line pt-7"><h2 className="text-lg font-semibold">Testar imagem manualmente</h2><p className="mt-1 text-sm text-muted">Analisa um JPEG diretamente com o VisionProvider, sem criar inspeção ou aplicar regras de EPI.</p>
      <div className="mt-5 grid gap-5 lg:grid-cols-[300px_1fr]">
        <label onDragOver={event => { event.preventDefault(); setDragging(true) }} onDragLeave={() => setDragging(false)} onDrop={drop}
          className={`flex min-h-48 cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed p-5 text-center ${dragging ? 'border-brand bg-teal-50' : 'border-line bg-white hover:border-brand'}`}>
          <Upload size={25} className="mb-3 text-brand" /><span className="text-sm font-semibold">Arraste um JPEG ou escolha um arquivo</span><span className="mt-1 text-xs text-muted">A imagem não é salva nesta análise manual.</span>
          <input type="file" accept="image/jpeg,.jpg,.jpeg" className="sr-only" onChange={event => chooseFile(event.target.files?.[0] ?? null)} />
        </label>
        <div className="space-y-4">{file && <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-line bg-white p-4"><div><p className="text-sm font-semibold">{file.name}</p><p className="text-xs text-muted">{(file.size / 1024).toFixed(1)} KB</p></div><Button onClick={analyze} disabled={busy}>{busy ? 'Analisando...' : 'Analisar imagem'}</Button></div>}
          {analyzeError && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{analyzeError}</p>}
          {preview && <div className="grid gap-3 sm:grid-cols-2"><div><p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Original</p><img src={preview} alt="JPEG selecionado para teste" className="h-52 w-full rounded-md bg-slate-100 object-contain" /></div><div><p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Resultado</p>{analysis?.annotated_image_base64 ? <img src={`data:image/jpeg;base64,${analysis.annotated_image_base64}`} alt="Resultado anotado da análise" className="h-52 w-full rounded-md bg-slate-100 object-contain" /> : <div className="flex h-52 items-center justify-center rounded-md bg-slate-100 text-sm text-muted">{analysis ? 'Sem imagem anotada' : 'Aguardando análise'}</div>}</div></div>}
          {analysis && <div className="rounded-lg border border-line bg-white p-4 text-sm"><p className="mb-3 font-semibold">Detecções · {analysis.processing_time_ms} ms</p>{analysis.detections.length ? analysis.detections.map((d, index) => <div key={index} className="flex justify-between border-t border-line py-2"><span>{d.label} · {(d.confidence * 100).toFixed(0)}%</span><span className="font-mono text-xs text-muted">[{d.bbox.join(', ')}]</span></div>) : <p className="text-muted">Nenhum objeto detectado.</p>}</div>}
        </div>
      </div>
    </section>

    <Dialog open={!!details} onOpenChange={open => { if (!open) setDetails(null) }} title={`Imagem da inspeção #${details?.inspection_id ?? ''}`} wide>
      {details && <div className="space-y-6 text-sm"><div className="grid gap-4 md:grid-cols-2"><div><p className="mb-2 font-semibold">Imagem recebida</p><AuthenticatedImage url={details.original_url} alt="JPEG original recebido do ESP" className="h-72 w-full rounded-md bg-slate-100 object-contain" /></div><div><p className="mb-2 font-semibold">Imagem processada</p>{details.annotated_url ? <AuthenticatedImage url={details.annotated_url} alt="JPEG processado com caixas de detecção" className="h-72 w-full rounded-md bg-slate-100 object-contain" /> : <div className="flex h-72 items-center justify-center rounded-md bg-slate-100 text-muted">Imagem anotada indisponível</div>}</div></div>
        <div className="grid grid-cols-2 gap-x-5 gap-y-3 border-y border-line py-4 sm:grid-cols-4">{[
          ['Inspeção', `#${details.inspection_id}`], ['Dispositivo', details.device_id], ['Colaborador', details.employee], ['Horário', dateTime(details.received_at)],
          ['Resolução', `${details.width} × ${details.height} px`], ['Tamanho', `${(details.size_bytes / 1024).toFixed(1)} KB`], ['Content-Type', details.content_type], ['Processamento', `${details.processing_time_ms ?? '—'} ms`],
        ].map(([label, value]) => <div key={label}><p className="text-xs text-muted">{label}</p><p className="mt-1 font-semibold">{value}</p></div>)}</div>
        <div className="grid gap-6 md:grid-cols-2"><div><h3 className="mb-2 font-semibold">Detecções e bounding boxes</h3>{details.detections.length ? <div className="divide-y divide-line rounded-md border border-line">{details.detections.map((d, index) => <div key={index} className="flex flex-wrap justify-between gap-2 p-3"><span className="font-semibold">{d.label} · {(d.confidence * 100).toFixed(0)}%</span><span className="font-mono text-xs text-muted">x1 {d.bbox[0]} · y1 {d.bbox[1]} · x2 {d.bbox[2]} · y2 {d.bbox[3]}</span></div>)}</div> : <p className="text-muted">Nenhum objeto detectado.</p>}</div><div className="space-y-3"><div><p className="mb-1 font-semibold">EPIs obrigatórios</p><PPEChips items={details.required_ppe} /></div><div><p className="mb-1 font-semibold">EPIs detectados</p><PPEChips items={details.detected_ppe} /></div><div><p className="mb-1 font-semibold">Ausentes</p><PPEChips items={details.missing_ppe} missing /></div><div className="pt-2"><StatusBadge status={details.status} /></div></div></div>
        {details.error && <p className="rounded-md bg-red-50 p-3 text-red-800">{details.error}</p>}
      </div>}
    </Dialog>
  </div>
}
