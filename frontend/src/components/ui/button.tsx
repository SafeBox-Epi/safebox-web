import type { ButtonHTMLAttributes } from 'react'
import { cn } from '../../lib/utils'

type Props = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'default' | 'outline' | 'ghost' | 'danger'; size?: 'default' | 'sm' }
export function Button({ className, variant = 'default', size = 'default', ...props }: Props) {
  return <button className={cn('inline-flex min-h-10 items-center justify-center gap-2 rounded-md font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50',
    size === 'sm' ? 'px-3 py-2 text-xs' : 'px-4 py-2.5 text-sm',
    variant === 'default' && 'bg-brand text-white hover:bg-[#11594f]',
    variant === 'outline' && 'border border-line bg-white text-ink hover:bg-slate-50',
    variant === 'ghost' && 'text-muted hover:bg-slate-100 hover:text-ink',
    variant === 'danger' && 'bg-red-50 text-red-700 hover:bg-red-100', className)} {...props}/>
}
