import { useEffect, useState } from 'react'
import {
  Camera, ClipboardCheck, Cpu, FlaskConical, Image, LayoutDashboard,
  LogOut, Menu, Radio, ShieldCheck, Users, X,
} from 'lucide-react'
import { Dashboard } from './pages/Dashboard'
import { DevImages } from './pages/dev/DevImages'
import { DevInspection } from './pages/dev/DevInspection'
import { DevMqtt } from './pages/dev/DevMqtt'
import { DevOverview } from './pages/dev/DevOverview'
import { Devices } from './pages/Devices'
import { Employees } from './pages/Employees'
import { Inspections } from './pages/Inspections'
import { Login } from './pages/Login'
import { Rules } from './pages/Rules'
import { Station } from './pages/Station'
import { clearToken, getToken } from './services/api'

const primaryNav = [
  { path: '/station', label: 'Estação SafeBox', icon: Camera },
  { path: '/', label: 'Visão geral', icon: LayoutDashboard },
  { path: '/inspections', label: 'Inspeções', icon: ClipboardCheck },
  { path: '/employees', label: 'Colaboradores', icon: Users },
  { path: '/ppe-rules', label: 'Regras de EPI', icon: ShieldCheck },
  { path: '/devices', label: 'Dispositivos', icon: Cpu },
]

const devNav = [
  { path: '/dev', label: 'Visão geral', icon: FlaskConical },
  { path: '/dev/images', label: 'Imagens', icon: Image },
  { path: '/dev/mqtt', label: 'MQTT', icon: Radio },
  { path: '/dev/inspection', label: 'Testar inspeção', icon: ClipboardCheck },
]

const allPaths = new Set([...primaryNav, ...devNav].map(item => item.path))

export default function App() {
  const [logged, setLogged] = useState(!!getToken())
  const [path, setPath] = useState(window.location.pathname)
  const [menuOpen, setMenuOpen] = useState(false)

  useEffect(() => {
    const onUnauthorized = () => setLogged(false)
    const onPopState = () => setPath(window.location.pathname)
    window.addEventListener('safebox-unauthorized', onUnauthorized)
    window.addEventListener('popstate', onPopState)
    return () => {
      window.removeEventListener('safebox-unauthorized', onUnauthorized)
      window.removeEventListener('popstate', onPopState)
    }
  }, [])

  useEffect(() => {
    if (!allPaths.has(path)) {
      window.history.replaceState(null, '', '/')
      setPath('/')
    }
  }, [path])

  function navigate(nextPath: string) {
    window.history.pushState(null, '', nextPath)
    setPath(nextPath)
    setMenuOpen(false)
    window.scrollTo(0, 0)
  }

  function logout() {
    clearToken()
    setLogged(false)
    navigate('/')
  }

  if (!logged) return <Login onLogin={() => setLogged(true)} />

  if (path === '/station') return <Station exit={() => navigate('/devices')} />

  const activePath = path
  const current = [...primaryNav, ...devNav].find(item => item.path === activePath)

  function navItem(item: typeof primaryNav[number]) {
    const Icon = item.icon
    const active = activePath === item.path
    return (
      <button
        key={item.path}
        onClick={() => navigate(item.path)}
        aria-current={active ? 'page' : undefined}
        className={`flex min-h-11 w-full items-center gap-3 rounded-md px-3 text-left text-sm transition-colors ${active ? 'bg-white/12 font-semibold text-white' : 'text-slate-300 hover:bg-white/5 hover:text-white'}`}
      >
        <Icon size={17} strokeWidth={1.8} />
        {item.label}
      </button>
    )
  }

  return (
    <div className="min-h-screen bg-canvas lg:flex">
      {menuOpen && <button aria-label="Fechar menu" onClick={() => setMenuOpen(false)} className="fixed inset-0 z-20 bg-navy/50 lg:hidden" />}
      <aside className={`fixed inset-y-0 left-0 z-30 flex w-60 flex-col bg-navy text-white transition-transform lg:sticky lg:top-0 lg:h-screen lg:translate-x-0 ${menuOpen ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="flex h-[72px] items-center justify-between border-b border-white/10 px-5">
          <div className="flex items-center gap-3">
            <ShieldCheck size={26} strokeWidth={1.6} className="text-[#7ac7b6]" />
            <div className="leading-tight"><strong className="block text-base tracking-tight">SafeBox</strong><span className="text-xs font-semibold tracking-[.16em] text-[#7ac7b6]">EPI</span></div>
          </div>
          <button onClick={() => setMenuOpen(false)} className="rounded p-2 lg:hidden" aria-label="Fechar menu"><X size={20} /></button>
        </div>
        <nav aria-label="Menu principal" className="space-y-1 px-3 py-5">{primaryNav.map(navItem)}</nav>
        <nav aria-label="Desenvolvimento" className="mt-3 border-t border-white/10 px-3 pt-5">
          <p className="mb-2 px-3 text-xs font-semibold uppercase tracking-widest text-[#9eb9b7]">Desenvolvimento</p>
          <div className="space-y-1">{devNav.map(navItem)}</div>
        </nav>
        <div className="mt-auto border-t border-white/10 p-3">
          <p className="px-3 py-2 text-xs text-[#adc0c1]">Acesso administrativo</p>
          <button onClick={logout} className="flex min-h-11 w-full items-center gap-3 rounded-md px-3 text-sm text-slate-300 hover:bg-white/5 hover:text-white"><LogOut size={17} />Sair</button>
        </div>
      </aside>
      <div className="min-w-0 flex-1">
        <header className="flex h-[72px] items-center justify-between border-b border-line bg-white px-5 sm:px-8">
          <div className="flex items-center gap-3">
            <button aria-label="Abrir menu" onClick={() => setMenuOpen(true)} className="rounded p-2 lg:hidden"><Menu size={21} /></button>
            <span className="text-sm text-muted">SafeBox</span><span className="text-line">/</span>
            <span className="text-sm font-semibold text-ink">{current?.label ?? 'Visão geral'}</span>
          </div>
          <span className="hidden text-xs font-medium text-muted sm:inline">Painel administrativo</span>
        </header>
        <main className="mx-auto max-w-[1480px] p-5 sm:p-8">
          {activePath === '/' ? <Dashboard navigate={navigate} />
            : activePath === '/inspections' ? <Inspections />
            : activePath === '/employees' ? <Employees />
            : activePath === '/ppe-rules' ? <Rules />
            : activePath === '/devices' ? <Devices />
            : activePath === '/dev' ? <DevOverview navigate={navigate} />
            : activePath === '/dev/images' ? <DevImages />
            : activePath === '/dev/mqtt' ? <DevMqtt />
            : <DevInspection />}
        </main>
      </div>
    </div>
  )
}
