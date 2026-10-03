import { useEffect, useRef, useState } from 'react'
import { Camera, ShieldCheck } from 'lucide-react'
import { api, getToken, json } from '../services/api'
import { useLoad } from '../hooks/useLoad'
import { Button } from '../components/ui/button'
import { PPEChips } from '../components/PPEChips'
import { AuthenticatedImage } from '../components/AuthenticatedImage'
import type { Device, Inspection } from '../types'

type Session = { session_id: string; device_id: string; employee_name: string; required_ppe: string[]; preview_session_id: string; state: string; error?: string; inspection?: Inspection }
type Step = 'badge' | 'position' | 'countdown' | 'checking' | 'result' | 'error'

export function Station({ exit }: { exit: () => void }) {
  const devices = useLoad<Device[]>('/devices', 5000)
  const [device, setDevice] = useState('safebox-01')
  const [badge, setBadge] = useState('')
  const [step, setStep] = useState<Step>('badge')
  const [session, setSession] = useState<Session | null>(null)
  const [result, setResult] = useState<Inspection | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [image, setImage] = useState('')
  const [count, setCount] = useState(3)
  const [left, setLeft] = useState(30)
  const active = useRef<string | null>(null)
  const generation = useRef(0)
  const imageUrl = useRef('')
  const deadline = useRef(0)
  const selected = devices.data?.find(d => d.device_id === device)

  function discardImage() {
    if (imageUrl.current) URL.revokeObjectURL(imageUrl.current)
    imageUrl.current = ''; setImage('')
  }
  async function reset() {
    generation.current++
    const id = active.current; active.current = null
    setSession(null); setResult(null); setStep('badge'); setBusy(false); setError(''); discardImage()
    if (id) await api(`/station/sessions/${id}`, { method: 'DELETE', keepalive: true }).catch(() => setError('Sessão anterior será liberada ao expirar. Aguarde antes de tentar novamente.'))
  }
  useEffect(() => () => {
    generation.current++
    if (active.current) void api(`/station/sessions/${active.current}`, { method: 'DELETE', keepalive: true }).catch(() => {})
    if (imageUrl.current) URL.revokeObjectURL(imageUrl.current)
  }, [])

  async function identify(event: React.FormEvent) {
    event.preventDefault()
    const attempt = ++generation.current
    setBusy(true); setError('')
    try {
      const value = await api<Session>('/station/sessions', { method: 'POST', body: json({ device_id: device, nfc_id: badge.trim() }), signal: AbortSignal.timeout(8000) })
      if (generation.current !== attempt) { void api(`/station/sessions/${value.session_id}`, { method: 'DELETE' }); return }
      active.current = value.session_id; setSession(value); deadline.current = Date.now()+30000; setLeft(30); setStep('position')
    } catch (err) { if (generation.current === attempt) setError((err as Error).message) }
    finally { if (generation.current === attempt) setBusy(false) }
  }

  useEffect(() => {
    if (!session || !['position', 'countdown'].includes(step)) return
    let cancelled = false
    const controller = new AbortController()
    let timer: number
    const tick = window.setInterval(() => {
      const seconds = Math.max(0, Math.ceil((deadline.current-Date.now())/1000)); setLeft(seconds)
      if (!seconds) { setError('Tempo de posicionamento esgotado. Inicie novamente.'); setStep('error') }
    }, 250)
    const hidden = () => { if (document.hidden) { setError('Posicionamento interrompido ao sair da aba. Inicie novamente.'); setStep('error'); void api(`/devices/${encodeURIComponent(session.device_id)}/preview/${session.preview_session_id}`, {method:'DELETE',keepalive:true}).catch(()=>{}) } }
    document.addEventListener('visibilitychange', hidden)
    async function poll() {
      try {
        const response = await fetch(`/api/devices/${encodeURIComponent(session!.device_id)}/preview/${session!.preview_session_id}/frame`, { headers: { Authorization: `Bearer ${getToken()}` }, cache:'no-store', signal: controller.signal })
        if (cancelled) return
        if (!response.ok) throw new Error('Prévia encerrada ou câmera indisponível. Inicie novamente.')
        if (response.status === 204) discardImage()
        else {
          const blob = await response.blob(); if (cancelled) return
          const url = URL.createObjectURL(blob); if (imageUrl.current) URL.revokeObjectURL(imageUrl.current)
          imageUrl.current = url; setImage(url)
        }
        if (!cancelled) timer = window.setTimeout(poll, 80)
      } catch (err) { if (!cancelled) { setError((err as Error).message); setStep('error') } }
    }
    void poll()
    return () => { cancelled=true; controller.abort(); window.clearTimeout(timer); window.clearInterval(tick); document.removeEventListener('visibilitychange',hidden) }
  }, [session, step])

  useEffect(() => {
    if (step !== 'countdown' || !session) return
    const attempt = generation.current
    const timer = window.setTimeout(() => {
      if (count > 1) { setCount(count-1); return }
      setStep('checking'); discardImage()
      api(`/station/sessions/${session.session_id}/capture`, {method:'POST', signal:AbortSignal.timeout(8000)})
        .catch(err => { if(generation.current===attempt) {setError(err.message);setStep('error')} })
    },1000)
    return () => window.clearTimeout(timer)
  }, [count, step, session])

  useEffect(() => {
    if (step !== 'checking' || !session) return
    let cancelled=false
    let timer: number
    const started=Date.now()
    async function poll() {
      try {
        if(Date.now()-started>115000) throw new Error('A estação não confirmou a conclusão. Confira Inspeções antes de repetir.')
        const state=await api<Session>(`/station/sessions/${session!.session_id}`, {signal:AbortSignal.timeout(5000)})
        if(cancelled) return
        if(state.state==='error') throw new Error(state.error || 'Falha na captura.')
        if(state.inspection && ['compliant','non_compliant','error'].includes(state.inspection.status)) {setResult(state.inspection);setStep('result');return}
        timer=window.setTimeout(poll,700)
      } catch(err) {if(!cancelled){setError((err as Error).message);setStep('error')}}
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
      <p className="rounded-md bg-amber-50 p-3 text-sm text-amber-900">Modo de teste: crachá digitado e análise de EPI simulada. A câmera e o envio da foto são reais.</p>
      <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-muted" aria-label="Etapas"><span className={step==='badge'?'font-bold text-brand':''}>1. Identificação</span><span className={['position','countdown'].includes(step)?'font-bold text-brand':''}>2. Posicionamento</span><span className={step==='checking'?'font-bold text-brand':''}>3. Verificação</span><span className={step==='result'?'font-bold text-brand':''}>4. Resultado</span></div>
      {step==='badge' ? <section className="mx-auto max-w-lg rounded-xl border border-line bg-white p-6 sm:p-8"><h1 className="text-3xl font-bold">Aproxime seu crachá</h1><p className="mt-3 text-muted">Enquanto não temos o leitor NFC, digite o código do crachá.</p><form onSubmit={identify} className="mt-6 space-y-5"><label className="block font-semibold">Estação<select className="mt-2 block min-h-12 w-full rounded-md border border-line bg-white px-3" value={device} onChange={e=>setDevice(e.target.value)}>{devices.data?.map(d=><option key={d.device_id} value={d.device_id}>{d.name} · {d.status==='online'?'Online':'Offline'}</option>)}</select></label><label className="block font-semibold">Código do crachá<input autoFocus maxLength={100} className="mt-2 block min-h-12 w-full rounded-md border border-line px-3" value={badge} onChange={e=>setBadge(e.target.value)} placeholder="Ex.: ABC123" required /></label><Button className="min-h-12 w-full" disabled={busy || selected?.status!=='online' || !badge.trim()}>{busy?'Identificando…':'Identificar e abrir câmera'}</Button></form>{devices.error&&<p role="alert" className="mt-3 text-red-700">{devices.error}</p>}</section>
      : <section className="rounded-xl border border-line bg-white p-6 sm:p-8"><h1 className="text-2xl font-bold">{step==='position'?`Olá, ${session?.employee_name}`:step==='countdown'?'Prepare-se para a foto':step==='checking'?'Verificando seus EPIs…':step==='error'?'Não foi possível concluir':result?.status==='compliant'?'EPIs conferidos — simulação':result?.status==='error'?'Falha na análise':'Confira os EPIs — simulação'}</h1>
        {session&&<div className="my-4 space-y-2"><p className="text-sm text-muted">EPIs exigidos para {session.employee_name}</p><PPEChips items={session.required_ppe}/></div>}
        {['position','countdown'].includes(step)&&<><p className="mb-4 text-muted">Posicione-se para mostrar todos os EPIs exigidos. Se houver botas, inclua os pés no enquadramento. Tempo restante: {left}s.</p><div className="relative mx-auto flex aspect-[4/3] max-w-2xl items-center justify-center overflow-hidden rounded-lg bg-slate-950 text-white">{image?<img src={image} alt="Prévia para posicionamento" className="h-full w-full object-contain"/>:<div className="text-center"><Camera className="mx-auto mb-3"/>Aguardando câmera…</div>}{step==='countdown'&&<span role="status" className="absolute rounded-xl bg-black/70 px-8 py-4 text-7xl font-bold">{count}</span>}</div><div className="mt-5 flex flex-wrap justify-center gap-3"><Button className="min-h-12 px-8" disabled={!image||step==='countdown'||left<4} onClick={()=>{setCount(3);setStep('countdown')}}>Estou pronto</Button><Button variant="outline" onClick={()=>void reset()}>Cancelar</Button></div><p className="mt-4 text-center text-sm text-muted">Se a câmera aquecer muito, cancele e desconecte o USB.</p></>}
        {step==='checking'&&<p role="status" className="py-16 text-center text-lg text-muted">O ESP está capturando e enviando a foto. Aguarde o resultado.</p>}
        {step==='result'&&result&&<div className="space-y-5"><p>Inspeção #{result.id}. {result.status==='error'?'O servidor não conseguiu analisar a foto.':'Este resultado é gerado pelo mock; não confirma o uso real dos equipamentos.'}</p>{result.status==='non_compliant'&&<div><p className="mb-2 font-semibold">Não detectados na simulação</p><PPEChips items={result.missing_ppe} missing/></div>}{result.annotated_image_url&&<AuthenticatedImage url={result.annotated_image_url} alt="Foto da inspeção com marcações simuladas" className="mx-auto max-h-80 max-w-full rounded-lg"/>}<div className="flex flex-wrap gap-3"><Button onClick={()=>void reset()}>Finalizar</Button><Button variant="outline" onClick={()=>void reset()}>Tentar novamente</Button></div><p className="text-sm text-muted">A estação volta ao início em 20 segundos.</p></div>}
        {step==='error'&&<Button className="mt-6" onClick={()=>void reset()}>Voltar ao início</Button>}
      </section>}
      {error&&<p role="alert" className="rounded-md bg-red-50 p-4 text-red-800">{error}</p>}
    </div>
  </main>
}
