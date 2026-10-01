import { useState, type FormEvent } from 'react'
import { ArrowRight, ShieldCheck } from 'lucide-react'
import { Button } from '../components/ui/button'
import { Input } from '../components/ui/input'
import { api, setToken } from '../services/api'

export function Login({ onLogin }: { onLogin: () => void }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const result = await api<{ access_token: string }>('/auth/login', {
        method: 'POST', body: JSON.stringify({ username, password }),
      })
      setToken(result.access_token)
      onLogin()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  return <main className="grid min-h-screen grid-rows-[auto_1fr] bg-white lg:grid-cols-[minmax(360px,48%)_1fr] lg:grid-rows-1">
    <section className="flex flex-col justify-between bg-navy px-7 py-8 text-white sm:px-12 lg:px-16 lg:py-12">
      <div className="flex items-center gap-3"><ShieldCheck size={30} strokeWidth={1.6} className="text-[#7ac7b6]" /><div className="leading-tight"><strong className="block text-lg tracking-tight">SafeBox</strong><span className="text-xs font-semibold tracking-[.18em] text-[#7ac7b6]">EPI</span></div></div>
      <div className="hidden max-w-md py-12 lg:block"><h2 className="text-3xl font-semibold leading-tight tracking-tight">Da leitura do crachá ao resultado da inspeção.</h2><p className="mt-4 max-w-sm text-sm leading-6 text-[#c4d6d5]">Acompanhe cada etapa da verificação de equipamentos de proteção individual.</p><ol className="mt-10 space-y-0 border-l border-white/25"><li className="relative pb-6 pl-6 text-sm before:absolute before:-left-[5px] before:top-1 before:h-2 before:w-2 before:rounded-full before:bg-[#7ac7b6]">Identificação por NFC</li><li className="relative pb-6 pl-6 text-sm before:absolute before:-left-[5px] before:top-1 before:h-2 before:w-2 before:rounded-full before:bg-[#7ac7b6]">Imagem e detecção de EPIs</li><li className="relative pl-6 text-sm before:absolute before:-left-[5px] before:top-1 before:h-2 before:w-2 before:rounded-full before:bg-[#7ac7b6]">Resultado da inspeção</li></ol></div>
      <p className="hidden text-xs text-[#a6c0bf] lg:block">ESP32-S3 · NFC · câmera · MQTT</p>
    </section>
    <section className="flex items-center justify-center px-6 py-12 sm:px-12"><div className="w-full max-w-sm"><h1 className="text-2xl font-bold tracking-tight">Entrar no painel</h1><p className="mt-2 text-sm leading-6 text-muted">Use sua conta administrativa para consultar inspeções e gerenciar o SafeBox.</p><form onSubmit={submit} className="mt-9 space-y-5"><label className="block text-sm font-semibold">Usuário<Input autoComplete="username" value={username} onChange={event => setUsername(event.target.value)} className="mt-2" required /></label><label className="block text-sm font-semibold">Senha<Input type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} className="mt-2" required /></label>{error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{error}</p>}<Button disabled={busy} type="submit" className="w-full">{busy ? 'Entrando...' : 'Entrar'}<ArrowRight size={16} /></Button></form></div></section>
  </main>
}
