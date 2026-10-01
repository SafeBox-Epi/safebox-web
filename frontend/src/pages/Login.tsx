import { useState, type FormEvent } from 'react'
import { ShieldCheck, ArrowRight } from 'lucide-react'
import { Button } from '../components/ui/button'
import { Input } from '../components/ui/input'
import { api, setToken } from '../services/api'

export function Login({ onLogin }: { onLogin: () => void }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try {
      const result = await api<{ access_token: string }>('/auth/login', { method: 'POST', body: JSON.stringify({ username, password }) })
      setToken(result.access_token); onLogin()
    } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  return <main className="flex min-h-screen items-center justify-center bg-navy px-4 py-12">
    <div className="w-full max-w-md">
      <div className="mb-9 flex items-center justify-center gap-3 text-white"><div className="rounded-xl bg-brand p-2.5"><ShieldCheck size={27}/></div><span className="font-[Manrope] text-2xl font-extrabold tracking-tight">SafeBox <span className="text-[#86ccc1]">EPI</span></span></div>
      <div className="rounded-2xl bg-white p-8 shadow-2xl sm:p-10">
        <div className="mb-7"><p className="mb-2 text-xs font-bold uppercase tracking-[.2em] text-brand">Acesso administrativo</p><h1 className="text-2xl font-extrabold">Bem-vindo de volta</h1><p className="mt-2 text-sm text-muted">Entre para acompanhar inspeções e gerenciar a estação.</p></div>
        <form onSubmit={submit} className="space-y-5">
          <label className="block text-sm font-semibold">Usuário<Input autoComplete="username" value={username} onChange={e => setUsername(e.target.value)} className="mt-2" required/></label>
          <label className="block text-sm font-semibold">Senha<Input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} className="mt-2" required/></label>
          {error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}
          <Button disabled={busy} type="submit" className="w-full">{busy ? 'Entrando...' : 'Entrar'}<ArrowRight size={16}/></Button>
        </form>
      </div>
      <p className="mt-6 text-center text-xs text-slate-400">Monitoramento de equipamentos de proteção individual</p>
    </div>
  </main>
}
