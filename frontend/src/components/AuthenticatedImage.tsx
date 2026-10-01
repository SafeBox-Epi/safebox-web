import { useEffect, useState } from 'react'
import { apiBlob } from '../services/api'

export function AuthenticatedImage({ url, alt, className = '' }: { url: string; alt: string; className?: string }) {
  const [src, setSrc] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    let objectUrl = ''
    setSrc('')
    setError('')
    apiBlob(url).then(blob => {
      objectUrl = URL.createObjectURL(blob)
      if (active) setSrc(objectUrl)
      else URL.revokeObjectURL(objectUrl)
    }).catch(err => { if (active) setError((err as Error).message) })
    return () => { active = false; if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [url])

  if (error) return <div className={`flex items-center justify-center bg-slate-100 p-4 text-center text-xs text-muted ${className}`}>{error}</div>
  if (!src) return <div className={`animate-pulse bg-slate-100 ${className}`} aria-label="Carregando imagem" />
  return <img src={src} alt={alt} className={className} />
}
