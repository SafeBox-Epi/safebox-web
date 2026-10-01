const API = '/api'
export const getToken = () => localStorage.getItem('safebox_token')
export const setToken = (value: string) => localStorage.setItem('safebox_token', value)
export const clearToken = () => localStorage.removeItem('safebox_token')

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (getToken()) headers.set('Authorization', `Bearer ${getToken()}`)
  if (options.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  let response: Response
  try { response = await fetch(`${API}${path}`, { ...options, headers }) }
  catch { throw new Error('Não foi possível conectar ao servidor.') }
  if (response.status === 401 && path !== '/auth/login') {
    clearToken()
    window.dispatchEvent(new Event('safebox-unauthorized'))
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail
    throw new Error(typeof detail === 'string' ? detail : 'Não foi possível concluir a operação.')
  }
  return response.status === 204 ? undefined as T : response.json()
}

export async function apiBlob(path: string): Promise<Blob> {
  const response = await fetch(path.startsWith('/api/') ? path : `${API}${path}`, {
    headers: { Authorization: `Bearer ${getToken()}` },
  })
  if (!response.ok) throw new Error('Imagem não disponível ou expirada.')
  return response.blob()
}

export const json = (value: unknown) => JSON.stringify(value)
export const dateTime = (value: string | null) => value ? new Date(value.endsWith('Z') || value.includes('+') ? value : `${value}Z`).toLocaleString('pt-BR') : '—'
export function timeAgo(value: string | null): string {
  if (!value) return 'Sem registro'
  const timestamp = new Date(value.endsWith('Z') || value.includes('+') ? value : `${value}Z`).getTime()
  const seconds = Math.max(0, Math.round((Date.now() - timestamp) / 1000))
  if (seconds < 60) return `há ${seconds} s`
  if (seconds < 3600) return `há ${Math.floor(seconds / 60)} min`
  if (seconds < 86400) return `há ${Math.floor(seconds / 3600)} h`
  return dateTime(value)
}
