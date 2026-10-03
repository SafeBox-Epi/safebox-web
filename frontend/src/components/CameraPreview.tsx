import { useCallback, useEffect, useRef, useState } from 'react'
import { Camera, Square, Video } from 'lucide-react'
import { api, getToken } from '../services/api'
import { Button } from './ui/button'
import type { Device } from '../types'

type PreviewSession = { session_id: string; duration_seconds: number }

export function CameraPreview({ device }: { device: Device }) {
  const base = `/devices/${encodeURIComponent(device.device_id)}/preview`
  const [session, setSession] = useState<PreviewSession | null>(null)
  const [image, setImage] = useState('')
  const [message, setMessage] = useState('Inicie a prévia para conferir o enquadramento.')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const generation = useRef(0)
  const current = useRef<string | null>(null)
  const objectUrl = useRef('')

  const clearImage = useCallback(() => {
    if (objectUrl.current) URL.revokeObjectURL(objectUrl.current)
    objectUrl.current = ''
    setImage('')
  }, [])
  const stop = useCallback((reason = 'Prévia encerrada.') => {
    generation.current++
    const id = current.current
    current.current = null
    setSession(null)
    setBusy(false)
    clearImage()
    setMessage(reason)
    if (id) void api(`${base}/${id}`, { method: 'DELETE', keepalive: true }).catch(() => {
      setError('Não foi possível confirmar a parada. A sessão expira automaticamente em até 30 segundos.')
    })
  }, [base, clearImage])

  useEffect(() => {
    const hidden = () => { if (document.hidden) stop('Prévia pausada ao sair desta aba.') }
    document.addEventListener('visibilitychange', hidden)
    return () => {
      document.removeEventListener('visibilitychange', hidden)
      generation.current++
      const id = current.current
      current.current = null
      if (id) void api(`${base}/${id}`, { method: 'DELETE', keepalive: true }).catch(() => {})
      if (objectUrl.current) URL.revokeObjectURL(objectUrl.current)
    }
  }, [base, stop])

  useEffect(() => {
    if (!session) return
    let cancelled = false
    let timer: number | undefined
    const controller = new AbortController()
    const deadline = Date.now() + session.duration_seconds * 1000
    const countdown = window.setInterval(() => {
      const left = Math.max(0, Math.ceil((deadline - Date.now()) / 1000))
      setSeconds(left)
      if (!left) stop('Limite de 30 segundos atingido. A prévia foi encerrada.')
    }, 250)
    async function poll() {
      try {
        const response = await fetch(`/api${base}/${session!.session_id}/frame`, {
          headers: { Authorization: `Bearer ${getToken()}` },
          cache: 'no-store', signal: controller.signal,
        })
        if (cancelled) return
        if (response.status === 410) { stop('Prévia encerrada pela estação ou pelo limite de tempo.'); return }
        if (!response.ok) throw new Error('Não foi possível receber a prévia. Confira a conexão e tente novamente.')
        if (response.status === 204) {
          clearImage()
          setMessage('Aguardando imagem da estação…')
        } else {
          const blob = await response.blob()
          if (cancelled) return
          const url = URL.createObjectURL(blob)
          if (objectUrl.current) URL.revokeObjectURL(objectUrl.current)
          objectUrl.current = url
          setImage(url)
          setMessage('Prévia ativa')
        }
        if (!cancelled) timer = window.setTimeout(poll, 80)
      } catch (err) {
        if (!cancelled) { stop(); setError((err as Error).message) }
      }
    }
    void poll()
    return () => { cancelled = true; controller.abort(); window.clearTimeout(timer); window.clearInterval(countdown) }
  }, [session, base, clearImage, stop])

  async function start() {
    const attempt = ++generation.current
    setBusy(true); setError('')
    try {
      const value = await api<PreviewSession>(base, { method: 'POST', signal: AbortSignal.timeout(5000) })
      if (generation.current !== attempt) {
        void api(`${base}/${value.session_id}`, { method: 'DELETE', keepalive: true }).catch(() => {})
        return
      }
      current.current = value.session_id
      setSeconds(value.duration_seconds); setSession(value)
      setMessage('Aguardando imagem da estação…')
    } catch (err) {
      if (generation.current === attempt) setError((err as Error).message)
    } finally { if (generation.current === attempt) setBusy(false) }
  }

  return <section aria-label={`Câmera de ${device.name}`} className="rounded-xl border border-line bg-white p-5 sm:p-6">
    <div className="mb-5 flex flex-wrap items-center justify-between gap-4">
      <div><h2 className="text-lg font-semibold">Câmera · {device.name}</h2>
        <p className="mt-1 text-sm text-muted">Confira o enquadramento antes da inspeção. A prévia não salva fotos.</p></div>
      {session ? <Button variant="danger" onClick={() => stop()}><Square size={16} aria-hidden="true" /> Parar prévia</Button>
        : <Button onClick={start} disabled={busy || device.status !== 'online'}><Video size={18} aria-hidden="true" />{busy ? 'Conectando…' : 'Iniciar prévia'}</Button>}
    </div>
    <div className="grid gap-5 lg:grid-cols-[minmax(0,640px)_minmax(180px,1fr)]">
      <div className="flex aspect-[4/3] w-full items-center justify-center overflow-hidden rounded-lg bg-slate-950 text-slate-200">
        {image ? <img src={image} alt={`Prévia da câmera de ${device.name}`} className="h-full w-full object-contain" />
          : <div className="max-w-xs p-6 text-center"><Camera className="mx-auto mb-3" size={32} aria-hidden="true" /><p className="text-sm">{message}</p></div>}
      </div>
      <div className="space-y-3 text-sm">
        <p role="status" className="font-semibold">{session ? `${message} · ${seconds}s restantes` : message}</p>
        <p className="text-muted">A sessão dura até 30 segundos e para ao sair desta página ou iniciar uma inspeção.</p>
        <p className="text-muted">Prévia rápida em 320 × 240; inspeções em 640 × 480. Nenhuma inspeção é criada ao abrir a prévia.</p>
        <p className="rounded-md bg-amber-50 p-3 text-amber-900">Se a câmera aquecer muito, pare a prévia e desconecte o USB. O limite de tempo não resolve um problema elétrico.</p>
        {error && <p role="alert" className="text-red-700">{error}</p>}
      </div>
    </div>
  </section>
}
