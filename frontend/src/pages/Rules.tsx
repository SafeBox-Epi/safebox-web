import { useState, type FormEvent } from 'react'
import { Pencil, Plus, Trash2 } from 'lucide-react'
import { Button } from '../components/ui/button'
import { Card } from '../components/ui/card'
import { Dialog } from '../components/ui/dialog'
import { Input } from '../components/ui/input'
import { PPEChips, ppeNames } from '../components/PPEChips'
import { useLoad } from '../hooks/useLoad'
import { api, json } from '../services/api'
import type { Rule } from '../types'

const empty = { name: '', role: '', sector: '', required_ppe: [] as string[] }
export function Rules() {
  const records = useLoad<Rule[]>('/ppe-rules')
  const capabilities = useLoad<{ supported_ppe: string[] }>('/ppe-rules/capabilities')
  const [editing, setEditing] = useState<Rule | null>(null)
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState(empty)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const supported = capabilities.data?.supported_ppe
  const unsupported = supported ? form.required_ppe.filter(item => !supported.includes(item)) : []
  function start(rule?: Rule) { setEditing(rule || null); setForm(rule ? { name: rule.name, role: rule.role || '', sector: rule.sector || '', required_ppe: [...rule.required_ppe] } : empty); setError(''); setOpen(true) }
  async function save(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try { await api(`/ppe-rules${editing ? `/${editing.id}` : ''}`, { method: editing ? 'PUT' : 'POST', body: json({ ...form, role: form.role || null, sector: form.sector || null }) }); setOpen(false); records.reload() }
    catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  async function remove(rule: Rule) {
    if (!window.confirm(`Excluir a regra ${rule.name}? Inspeções anteriores permanecem salvas.`)) return
    try { await api(`/ppe-rules/${rule.id}`, { method: 'DELETE' }); records.reload() }
    catch (err) { setError((err as Error).message) }
  }
  function toggle(item: string) { setForm({ ...form, required_ppe: form.required_ppe.includes(item) ? form.required_ppe.filter(p => p !== item) : [...form.required_ppe, item] }) }
  return <div className="space-y-6"><div className="flex flex-wrap items-end justify-between gap-4"><div><h1 className="text-2xl font-bold tracking-tight">Regras de EPI</h1><p className="mt-1 text-sm text-muted">Defina os equipamentos exigidos por função e setor.</p></div><Button onClick={() => start()}><Plus size={17}/> Nova regra</Button></div>
    {(records.error || error && !open) && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{records.error || error}</p>}
    <Card className="overflow-x-auto"><table className="data-table w-full min-w-[650px] text-left text-sm"><thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted"><tr>{['Regra','Função','Setor','EPIs obrigatórios',''].map(h => <th key={h} className="px-5 py-4">{h}</th>)}</tr></thead><tbody className="divide-y divide-line">{records.data?.map(rule => <tr key={rule.id} className="hover:bg-slate-50"><td className="px-5 py-4 font-semibold">{rule.name}</td><td className="px-5 py-4">{rule.role || 'Qualquer'}</td><td className="px-5 py-4">{rule.sector || 'Qualquer'}</td><td className="px-5 py-4"><PPEChips items={rule.required_ppe}/></td><td className="whitespace-nowrap px-5 py-4"><button aria-label={`Editar ${rule.name}`} onClick={() => start(rule)} className="rounded-lg p-2 text-brand hover:bg-teal-50"><Pencil size={16}/></button><button aria-label={`Excluir ${rule.name}`} onClick={() => remove(rule)} className="rounded-lg p-2 text-red-600 hover:bg-red-50"><Trash2 size={16}/></button></td></tr>)}{!records.loading && !records.data?.length && <tr><td colSpan={5} className="px-6 py-12 text-center text-muted">Nenhuma regra cadastrada.</td></tr>}</tbody></table></Card>
    <Dialog open={open} onOpenChange={setOpen} title={editing ? 'Editar regra' : 'Nova regra'}>
      <form onSubmit={save} className="space-y-4">
        <label className="block text-sm font-semibold">Nome da regra<Input className="mt-1.5" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} required/></label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block text-sm font-semibold">Função<Input className="mt-1.5" value={form.role} onChange={e => setForm({ ...form, role: e.target.value })} placeholder="Qualquer função"/></label>
          <label className="block text-sm font-semibold">Setor<Input className="mt-1.5" value={form.sector} onChange={e => setForm({ ...form, sector: e.target.value })} placeholder="Qualquer setor"/></label>
        </div>
        <p className="text-xs text-muted">Preencha ao menos função ou setor. Regras que combinam ambos têm prioridade.</p>
        <fieldset>
          <legend className="mb-2 text-sm font-semibold">EPIs obrigatórios</legend>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {Object.entries(ppeNames).map(([key, label]) => {
              const checked = form.required_ppe.includes(key)
              return <label key={key} className={`flex cursor-pointer items-center gap-2 rounded-lg border p-3 text-sm ${checked ? 'border-brand bg-teal-50 text-brand' : 'border-line'}`}>
                <input type="checkbox" checked={checked} onChange={() => toggle(key)}/>{label}
              </label>
            })}
          </div>
        </fieldset>
        {supported && <p className="text-xs text-muted">O analisador verifica {supported.map(item => ppeNames[item] || item).join(', ')}.</p>}
        {!!unsupported.length && <p role="alert" className="text-sm text-amber-800">A inspeção automática desta regra requer um modelo que verifique {unsupported.map(item => ppeNames[item] || item).join(', ')}.</p>}
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <div className="flex justify-end gap-2 pt-2"><Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancelar</Button><Button disabled={busy} type="submit">Salvar</Button></div>
      </form>
    </Dialog>
  </div>
}
