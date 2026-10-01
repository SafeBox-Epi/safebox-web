import { useEffect, useState } from 'react'
import { ClipboardCheck, Cpu, LayoutDashboard, LogOut, Menu, ShieldCheck, Users, X } from 'lucide-react'
import { Dashboard } from './pages/Dashboard'
import { Devices } from './pages/Devices'
import { Employees } from './pages/Employees'
import { Inspections } from './pages/Inspections'
import { Login } from './pages/Login'
import { Rules } from './pages/Rules'
import { clearToken, getToken } from './services/api'

const nav = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'inspections', label: 'Inspeções', icon: ClipboardCheck },
  { id: 'employees', label: 'Colaboradores', icon: Users },
  { id: 'rules', label: 'Regras de EPI', icon: ShieldCheck },
  { id: 'devices', label: 'Dispositivos', icon: Cpu },
]

export default function App() {
  const [logged, setLogged] = useState(!!getToken())
  const [page, setPage] = useState('dashboard')
  const [menu, setMenu] = useState(false)
  useEffect(() => { const logout = () => setLogged(false); window.addEventListener('safebox-unauthorized', logout); return () => window.removeEventListener('safebox-unauthorized', logout) }, [])
  if (!logged) return <Login onLogin={() => setLogged(true)}/>
  function navigate(value: string) { setPage(value); setMenu(false) }
  function logout() { clearToken(); setLogged(false) }
  return <div className="min-h-screen bg-canvas lg:flex">
    {menu && <button aria-label="Fechar menu" onClick={() => setMenu(false)} className="fixed inset-0 z-20 bg-navy/50 lg:hidden"/>}
    <aside className={`fixed inset-y-0 left-0 z-30 flex w-64 flex-col bg-navy text-white transition-transform lg:sticky lg:top-0 lg:h-screen lg:translate-x-0 ${menu ? 'translate-x-0' : '-translate-x-full'}`}>
      <div className="flex h-20 items-center justify-between border-b border-white/10 px-6"><div className="flex items-center gap-2.5"><span className="rounded-lg bg-brand p-2"><ShieldCheck size={21}/></span><span className="font-[Manrope] text-lg font-extrabold">SafeBox <span className="text-[#86ccc1]">EPI</span></span></div><button onClick={() => setMenu(false)} className="lg:hidden"><X size={20}/></button></div>
      <p className="px-6 pb-3 pt-9 text-[10px] font-bold uppercase tracking-[.2em] text-slate-500">Navegação</p><nav className="space-y-1 px-3">{nav.map(({ id, label, icon: Icon }) => <button key={id} onClick={() => navigate(id)} className={`flex w-full items-center gap-3 rounded-lg px-3 py-3 text-left text-sm font-semibold transition-colors ${page === id ? 'bg-brand text-white' : 'text-slate-400 hover:bg-white/5 hover:text-white'}`}><Icon size={18}/>{label}</button>)}</nav>
      <div className="mt-auto border-t border-white/10 p-4"><div className="mb-3 rounded-lg bg-white/5 px-3 py-3"><p className="text-xs font-semibold">Painel administrativo</p><p className="mt-1 text-xs text-slate-400">SafeBox EPI</p></div><button onClick={logout} className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm text-slate-400 hover:bg-white/5 hover:text-white"><LogOut size={17}/> Sair</button></div>
    </aside>
    <div className="min-w-0 flex-1"><header className="flex h-20 items-center justify-between border-b border-line bg-white px-5 sm:px-8"><div className="flex items-center gap-3"><button aria-label="Abrir menu" onClick={() => setMenu(true)} className="rounded-lg p-2 text-ink lg:hidden"><Menu size={21}/></button><span className="text-sm font-semibold text-muted">SafeBox EPI <span className="mx-2 text-slate-300">/</span> <span className="text-ink">{nav.find(item => item.id === page)?.label}</span></span></div><span className="hidden rounded-full bg-teal-50 px-3 py-1.5 text-xs font-bold text-brand sm:inline">Admin</span></header>
      <main className="mx-auto max-w-[1500px] p-5 sm:p-8">{page === 'dashboard' ? <Dashboard navigate={navigate}/> : page === 'inspections' ? <Inspections/> : page === 'employees' ? <Employees/> : page === 'rules' ? <Rules/> : <Devices/>}</main>
    </div>
  </div>
}
