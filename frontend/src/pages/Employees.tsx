import { useState, type FormEvent } from 'react'
import { Pencil, Plus, UserRoundX } from 'lucide-react'
import { Button } from '../components/ui/button'
import { Card } from '../components/ui/card'
import { Dialog } from '../components/ui/dialog'
import { Input } from '../components/ui/input'
import { useLoad } from '../hooks/useLoad'
import { api, dateTime, json } from '../services/api'
import type { Employee } from '../types'

const empty = { name: '', nfc_id: '', role: '', sector: '', active: true }
export function Employees() {
  const records = useLoad<Employee[]>('/employees')
  const [editing, setEditing] = useState<Employee | null>(null)
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState(empty)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  function start(employee?: Employee) { setEditing(employee || null); setForm(employee ? { name: employee.name, nfc_id: employee.nfc_id, role: employee.role, sector: employee.sector, active: employee.active } : empty); setError(''); setOpen(true) }
  async function save(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try { await api(`/employees${editing ? `/${editing.id}` : ''}`, { method: editing ? 'PUT' : 'POST', body: json(form) }); setOpen(false); records.reload() }
    catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  async function deactivate(employee: Employee) {
    if (!window.confirm(`Desativar ${employee.name}?`)) return
    try { await api(`/employees/${employee.id}`, { method: 'DELETE' }); records.reload() }
    catch (err) { setError((err as Error).message) }
  }
  return <div className="space-y-6"><div className="flex flex-wrap items-end justify-between gap-4"><div><p className="text-xs font-bold uppercase tracking-[.18em] text-brand">Cadastro</p><h1 className="mt-1 text-2xl font-extrabold sm:text-3xl">Colaboradores</h1><p className="mt-1 text-sm text-muted">Gerencie crachás e informações dos trabalhadores.</p></div><Button onClick={() => start()}><Plus size={17}/> Novo colaborador</Button></div>
    {(records.error || error && !open) && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{records.error || error}</p>}
    <Card className="overflow-x-auto"><table className="w-full min-w-[700px] text-left text-sm"><thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted"><tr>{['Nome','NFC','Função','Setor','Criado em','Situação',''].map(h => <th key={h} className="px-5 py-4">{h}</th>)}</tr></thead><tbody className="divide-y divide-line">{records.data?.map(e => <tr key={e.id} className="hover:bg-slate-50"><td className="px-5 py-4 font-semibold">{e.name}</td><td className="px-5 py-4 font-mono text-xs">{e.nfc_id}</td><td className="px-5 py-4">{e.role}</td><td className="px-5 py-4">{e.sector}</td><td className="whitespace-nowrap px-5 py-4 text-muted">{dateTime(e.created_at)}</td><td className="px-5 py-4"><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${e.active ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-muted'}`}>{e.active ? 'Ativo' : 'Inativo'}</span></td><td className="whitespace-nowrap px-5 py-4"><button aria-label={`Editar ${e.name}`} onClick={() => start(e)} className="rounded-lg p-2 text-brand hover:bg-teal-50"><Pencil size={16}/></button>{e.active && <button aria-label={`Desativar ${e.name}`} onClick={() => deactivate(e)} className="rounded-lg p-2 text-red-600 hover:bg-red-50"><UserRoundX size={16}/></button>}</td></tr>)}{!records.loading && !records.data?.length && <tr><td colSpan={7} className="px-6 py-12 text-center text-muted">Nenhum colaborador cadastrado.</td></tr>}</tbody></table></Card>
    <Dialog open={open} onOpenChange={setOpen} title={editing ? 'Editar colaborador' : 'Novo colaborador'}><form onSubmit={save} className="space-y-4">{([['name','Nome'],['nfc_id','Identificador NFC'],['role','Função'],['sector','Setor']] as const).map(([key,label]) => <label key={key} className="block text-sm font-semibold">{label}<Input className="mt-1.5" value={form[key]} onChange={event => setForm({ ...form, [key]: event.target.value })} required/></label>)}<label className="flex items-center gap-2 text-sm font-semibold"><input type="checkbox" checked={form.active} onChange={event => setForm({ ...form, active: event.target.checked })}/> Ativo</label>{error && <p role="alert" className="text-sm text-red-700">{error}</p>}<div className="flex justify-end gap-2 pt-2"><Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancelar</Button><Button disabled={busy} type="submit">Salvar</Button></div></form></Dialog>
  </div>
}
