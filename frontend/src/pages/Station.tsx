import { useEffect, useRef, useState } from 'react'
import { Camera, ShieldCheck } from 'lucide-react'
import { api, getToken, json } from '../services/api'
import { useLoad } from '../hooks/useLoad'
import { Button } from '../components/ui/button'
import { PPEChips } from '../components/PPEChips'
import { AuthenticatedImage } from '../components/AuthenticatedImage'
import type { Device, Inspection } from '../types'

type Session = {
  session_id: string
  device_id: string
  employee_name: string
  required_ppe: string[]
  preview_session_id: string
  preview_remaining_ms: number
  vision_provider: string
  state: 'positioning' | 'requested' | 'capturing' | 'done' | 'error'
  error?: string | null
  inspection?: Inspection
}
type Step = 'badge' | 'position' | 'countdown' | 'checking' | 'result' | 'error'

export function Station({ exit }: { exit: () => void }) {
  const devices = useLoad<Device[]>('/devices', 5000)
  const [device, setDevice] = useState('')
  const [badge, setBadge] = useState('')
  const [step, setStep] = useState<Step>('badge')
  const [session, setSession] = useState<Session | null>(null)
  const [result, setResult] = useState<Inspection | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [image, setImage] = useState('')
  const [count, setCount] = useState(3)
  const [left, setLeft] = useState(0)
  const active = useRef<string | null>(null)
  const generation = useRef(0)
  const imageUrl = useRef('')
  const deadline = useRef(0)
  const available = devices.data?.filter(d => d.status === 'online' && d.preview_supported) ?? []
  const selected = device ? available.find(d => d.device_id === device) : available[0]
  const positioning = step === 'position' || step === 'countdown'
  const mock = session?.vision_provider === 'mock'

  function discardImage() {
    if (imageUrl.current) URL.revokeObjectURL(imageUrl.current)
    imageUrl.current = ''; setImage('')
  }
  async function reset() {
    const attempt = ++generation.current
    const id = active.current; active.current = null
    setBadge(''); setSession(null); setResult(null); setStep('badge'); setError(''); discardImage()
    setBusy(Boolean(id))
    if (!id) return
    try {
      await api(`/station/sessions/${id}`, { method: 'DELETE', keepalive: true, signal: AbortSignal.timeout(5000) })
    } catch {
      if (generation.current === attempt) setError('Sessão anterior será liberada ao expirar. Aguarde antes de tentar novamente.')
    } finally {
      if (generation.current === attempt) setBusy(false)
    }
  }
  useEffect(() => () => {
    generation.current++
    if (active.current) void api(`/station/sessions/${active.current}`, { method: 'DELETE', keepalive: true }).catch(() => {})
    if (imageUrl.current) URL.revokeObjectURL(imageUrl.current)
  }, [])

  async function identify(event: React.FormEvent) {
    event.preventDefault()
    if (!selected || busy || !badge.trim()) return
    const attempt = ++generation.current
    setBusy(true); setError('')
    try {
      const value = await api<Session>('/station/sessions', { method: 'POST', body: json({ device_id: selected.device_id, nfc_id: badge.trim() }), signal: AbortSignal.timeout(8000) })
      if (generation.current !== attempt) {
        void api(`/station/sessions/${value.session_id}`, { method: 'DELETE', keepalive: true }).catch(() => {})
        return
      }
      active.current = value.session_id
      deadline.current = performance.now() + value.preview_remaining_ms
      setLeft(Math.ceil(value.preview_remaining_ms / 1000))
      setSession(value); setStep('position')
    } catch (err) { if (generation.current === attempt) setError((err as Error).message) }
    finally { if (generation.current === attempt) setBusy(false) }
  }

  useEffect(() => {
    if (!session || !positioning) return
    const path = `/api/devices/${encodeURIComponent(session.device_id)}/preview/${session.preview_session_id}/frame`
    let cancelled = false
    const controller = new AbortController()
    let timer: number
    const tick = window.setInterval(() => {
      const seconds = Math.max(0, Math.ceil((deadline.current - performance.now()) / 1000))
      setLeft(seconds)
      if (!seconds) { setError('Tempo de posicionamento esgotado. Inicie novamente.'); setStep('error') }
    }, 250)
    const hidden = () => {
      if (document.hidden) {
        setError('Posicionamento interrompido ao sair da aba. Inicie novamente.')
        setStep('error')
      }
    }
    document.addEventListener('visibilitychange', hidden)
    async function poll() {
      try {
        const response = await fetch(path, {
          headers: { Authorization: `Bearer ${getToken()}` }, cache: 'no-store',
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]),
        })
        if (cancelled) return
        if (!response.ok) throw new Error('Prévia encerrada ou câmera indisponível. Inicie novamente.')
        if (response.status === 204) discardImage()
        else {
          const blob = await response.blob(); if (cancelled) return
          const url = URL.createObjectURL(blob); if (imageUrl.current) URL.revokeObjectURL(imageUrl.current)
          imageUrl.current = url; setImage(url)
        }
        if (!cancelled) timer = window.setTimeout(poll, 120)
      } catch (err) { if (!cancelled) { setError((err as Error).message); setStep('error') } }
    }
    void poll()
    return () => { cancelled=true; controller.abort(); window.clearTimeout(timer); window.clearInterval(tick); document.removeEventListener('visibilitychange',hidden) }
  }, [session, positioning])

  useEffect(() => {
    if (step !== 'countdown' || !session) return
    const attempt = generation.current
    const path = `/station/sessions/${session.session_id}`
    const timer = window.setTimeout(async () => {
      if (count > 1) { setCount(count - 1); return }
      setStep('checking'); discardImage()
      try {
        await api(`${path}/capture`, { method: 'POST', signal: AbortSignal.timeout(8000) })
      } catch (err) {
        const status = await api<Session>(path, { signal: AbortSignal.timeout(5000) }).catch(() => null)
        if (generation.current === attempt && status?.state === 'positioning') {
          setError((err as Error).message); setStep('error')
        }
      }
    }, 1000)
    return () => window.clearTimeout(timer)
  }, [count, step, session])

  useEffect(() => {
    if (step !== 'checking' || !session) return
    let cancelled = false
    let timer: number
    const started = performance.now()
    const path = `/station/sessions/${session.session_id}`
    async function poll() {
      try {
        const status = await api<Session>(path, { signal: AbortSignal.timeout(5000) })
        if (cancelled) return
        if (status.inspection && ['compliant', 'non_compliant', 'error'].includes(status.inspection.status)) {
          setResult(status.inspection); setStep('result'); return
        }
        if (status.state === 'error') {
          setError(status.error || 'Falha na captura.'); setStep('error'); return
        }
      } catch {
        if (cancelled) return
      }
      if (performance.now() - started >= 115_000) {
        setError('A estação não confirmou a conclusão. Confira Inspeções antes de repetir.'); setStep('error'); return
      }
      timer = window.setTimeout(poll, 700)
    }
    void poll()
    return ()=>{cancelled=true;window.clearTimeout(timer)}
  },[step,session])

  useEffect(()=>{
    if(step!=='error'||!session) return
    void api(`/devices/${encodeURIComponent(session.device_id)}/preview/${session.preview_session_id}`, {method:'DELETE',keepalive:true}).catch(()=>{})
  },[step,session])

  useEffect(()=>{
    if(step!=='result') return
    const timer=window.setTimeout(()=>{void reset()},20000)
    return()=>window.clearTimeout(timer)
  },[step])

  return <main className="min-h-screen bg-canvas px-5 py-6 sm:px-10">
    <header className="mx-auto mb-8 flex max-w-5xl flex-wrap items-center justify-between gap-3"><div className="flex items-center gap-3"><ShieldCheck className="text-brand" size={30}/><span className="text-xl font-bold">Estação SafeBox</span></div><Button variant="outline" onClick={()=>{void reset();exit()}}>Voltar ao painel</Button></header>
    <div className="mx-auto max-w-5xl space-y-6">
      {mock && <p className="rounded-md bg-amber-50 p-3 text-sm text-amber-900">A análise de EPI está em modo de simulação.</p>}
      <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-muted" aria-label="Etapas"><span className={step==='badge'?'font-bold text-brand':''}>1. Identificação</span><span className={['position','countdown'].includes(step)?'font-bold text-brand':''}>2. Posicionamento</span><span className={step==='checking'?'font-bold text-brand':''}>3. Verificação</span><span className={step==='result'?'font-bold text-brand':''}>4. Resultado</span></div>
      {step==='badge' ? <section className="mx-auto max-w-lg rounded-xl border border-line bg-white p-6 sm:p-8">
        <h1 className="text-3xl font-bold">Identificação por crachá</h1>
        <p className="mt-3 text-muted">Digite o código do crachá para iniciar a inspeção pelo navegador.</p>
        <form onSubmit={identify} className="mt-6 space-y-5">
          <label className="block font-semibold">Estação
            <select className="mt-2 block min-h-12 w-full rounded-md border border-line bg-white px-3"
              value={selected?.device_id ?? ''} onChange={e => setDevice(e.target.value)} disabled={!available.length || busy}>
              {!selected && <option value="">{available.length ? 'Selecione uma estação' : devices.loading && !devices.data ? 'Carregando…' : 'Nenhuma estação com câmera online'}</option>}
              {available.map(d => <option key={d.device_id} value={d.device_id}>{d.name}</option>)}
            </select>
          </label>
          <label className="block font-semibold">Código do crachá
            <input autoFocus maxLength={100} className="mt-2 block min-h-12 w-full rounded-md border border-line px-3"
              value={badge} onChange={e => setBadge(e.target.value)} placeholder="Ex.: ABC123" required />
          </label>
          <Button className="min-h-12 w-full" disabled={busy || !selected || !badge.trim()}>
            {busy ? 'Aguarde…' : 'Identificar e abrir câmera'}
          </Button>
        </form>
        {devices.error && <p role="alert" className="mt-3 text-red-700">{devices.error}</p>}
      </section>
      : <section className="rounded-xl border border-line bg-white p-6 sm:p-8"><h1 className="text-2xl font-bold">{step==='position'?`Olá, ${session?.employee_name}`:step==='countdown'?'Prepare-se para a foto':step==='checking'?'Verificando seus EPIs…':step==='error'?'Não foi possível concluir':result?.status==='compliant'?'EPIs detectados':result?.status==='error'?'Falha na análise':'Confira os EPIs'}</h1>
        {session&&<div className="my-4 space-y-2"><p className="text-sm text-muted">EPIs exigidos para {session.employee_name}</p><PPEChips items={session.required_ppe}/></div>}
        {positioning && <><p className="mb-4 text-muted">Mostre todos os EPIs exigidos no enquadramento. A câmera fica disponível por mais {left}s.</p><div className="relative mx-auto flex aspect-[4/3] max-w-2xl items-center justify-center overflow-hidden rounded-lg bg-slate-950 text-white">{image?<img src={image} alt="Prévia para posicionamento" className="h-full w-full object-contain"/>:<div className="text-center"><Camera className="mx-auto mb-3"/>Aguardando câmera…</div>}{step==='countdown'&&<span role="status" className="absolute rounded-xl bg-black/70 px-8 py-4 text-7xl font-bold">{count}</span>}</div><div className="mt-5 flex flex-wrap justify-center gap-3"><Button className="min-h-12 px-8" disabled={!image||step==='countdown'||left<4} onClick={()=>{setCount(3);setStep('countdown')}}>Estou pronto</Button><Button variant="outline" onClick={()=>void reset()}>Cancelar</Button></div></>}
        {step==='checking'&&<p role="status" className="py-16 text-center text-lg text-muted">O ESP está capturando e enviando a foto. Aguarde o resultado.</p>}
        {step==='result'&&result&&<div className="space-y-5"><p>Inspeção #{result.id}. {result.status==='error' && (result.error || 'O servidor não conseguiu analisar a foto.')}</p>{result.status==='non_compliant'&&<div><p className="mb-2 font-semibold">EPIs não detectados{mock ? ' na simulação' : ''}</p><PPEChips items={result.missing_ppe} missing/></div>}{result.annotated_image_url&&<AuthenticatedImage url={result.annotated_image_url} alt="Foto da inspeção com marcações" className="mx-auto max-h-80 max-w-full rounded-lg"/>}<Button onClick={()=>void reset()}>Finalizar</Button><p className="text-sm text-muted">A estação volta ao início em 20 segundos.</p></div>}
        {step==='error'&&<Button className="mt-6" onClick={()=>void reset()}>Voltar ao início</Button>}
      </section>}
      {error&&<p role="alert" className="rounded-md bg-red-50 p-4 text-red-800">{error}</p>}
    </div>
  </main>
}
