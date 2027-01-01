import React from 'react';
import { X } from 'lucide-react';

type BtnVariant = 'default' | 'primary' | 'danger' | 'dark' | 'ghost';
type BtnSize = 'sm' | 'md';

export const Button: React.FC<
  React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: BtnVariant; size?: BtnSize }
> = ({ variant = 'default', size = 'md', className = '', type = 'button', ...props }) => {
  const styles: Record<BtnVariant, string> = {
    default: 'bg-white text-slate-800 border border-slate-200 hover:bg-slate-50',
    primary: 'bg-indigo-600 text-white border border-transparent hover:bg-indigo-700 shadow-sm',
    dark: 'bg-slate-900 text-white border border-transparent hover:bg-slate-800',
    danger: 'bg-red-50 text-red-700 border border-red-200 hover:bg-red-100',
    ghost: 'bg-transparent text-slate-600 border border-transparent hover:bg-slate-100',
  };
  const sizes: Record<BtnSize, string> = {
    sm: 'h-7 px-2.5 text-[11.5px] rounded-md gap-1.5',
    md: 'h-9 px-3.5 text-xs rounded-lg gap-1.5 min-h-[36px] md:min-h-[34px]',
  };
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center font-semibold whitespace-nowrap transition disabled:opacity-50 disabled:cursor-not-allowed focus:outline-none focus:ring-2 focus:ring-indigo-500/30 ${styles[variant]} ${sizes[size]} ${className}`}
      {...props}
    />
  );
};

export const Card: React.FC<{ children: React.ReactNode; className?: string }> = ({ children, className = '' }) => (
  <div className={`bg-white border border-slate-200 rounded-xl p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)] min-w-0 ${className}`}>
    {children}
  </div>
);

export const Input: React.FC<React.InputHTMLAttributes<HTMLInputElement> & { label?: string }> = ({
  label,
  className = '',
  id,
  ...props
}) => (
  <div className="flex flex-col gap-1 min-w-0">
    {label && (
      <label htmlFor={id} className="text-[11.5px] font-semibold text-slate-700">
        {label}
      </label>
    )}
    <input
      id={id}
      className={`w-full h-9 px-3 rounded-lg border border-slate-200 bg-white text-[13px] text-slate-900 placeholder:text-slate-400 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15 ${className}`}
      {...props}
    />
  </div>
);

export const Select: React.FC<React.SelectHTMLAttributes<HTMLSelectElement> & { label?: string }> = ({
  label,
  className = '',
  id,
  children,
  ...props
}) => (
  <div className="flex flex-col gap-1 min-w-0">
    {label && (
      <label htmlFor={id} className="text-[11.5px] font-semibold text-slate-700">
        {label}
      </label>
    )}
    <select
      id={id}
      className={`w-full h-9 px-2.5 rounded-lg border border-slate-200 bg-white text-[13px] text-slate-900 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15 ${className}`}
      {...props}
    >
      {children}
    </select>
  </div>
);

export const Textarea: React.FC<React.TextareaHTMLAttributes<HTMLTextAreaElement> & { label?: string }> = ({
  label,
  className = '',
  id,
  ...props
}) => (
  <div className="flex flex-col gap-1 min-w-0">
    {label && (
      <label htmlFor={id} className="text-[11.5px] font-semibold text-slate-700">
        {label}
      </label>
    )}
    <textarea
      id={id}
      className={`w-full p-3 rounded-lg border border-slate-200 bg-white text-[13px] leading-relaxed text-slate-900 placeholder:text-slate-400 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15 resize-y ${className}`}
      {...props}
    />
  </div>
);

type BadgeTone = 'neutral' | 'green' | 'amber' | 'red' | 'indigo';
export const Badge: React.FC<{ tone?: BadgeTone; children: React.ReactNode; className?: string }> = ({
  tone = 'neutral',
  children,
  className = '',
}) => {
  const tones: Record<BadgeTone, string> = {
    neutral: 'bg-slate-100 text-slate-700 border-slate-200',
    green: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    amber: 'bg-amber-50 text-amber-800 border-amber-200',
    red: 'bg-red-50 text-red-700 border-red-200',
    indigo: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  };
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold border whitespace-nowrap ${tones[tone]} ${className}`}>
      {children}
    </span>
  );
};

export const PageHeader: React.FC<{ title: string; subtitle?: string; actions?: React.ReactNode }> = ({
  title,
  subtitle,
  actions,
}) => (
  <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5 pb-3 border-b border-slate-200">
    <div className="min-w-0">
      <h1 className="text-lg sm:text-xl font-bold tracking-tight text-slate-900 leading-tight">{title}</h1>
      {subtitle && <p className="text-xs text-slate-500 mt-0.5 leading-snug">{subtitle}</p>}
    </div>
    {actions && <div className="flex items-center gap-2 flex-wrap">{actions}</div>}
  </div>
);

export const Modal: React.FC<{
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  maxWidth?: string;
  children: React.ReactNode;
}> = ({ open, onClose, title, subtitle, maxWidth = 'max-w-xl', children }) => {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-3 sm:p-4" onClick={onClose}>
      <div
        className={`w-full ${maxWidth} max-h-[90vh] overflow-y-auto bg-white rounded-xl border border-slate-200 shadow-2xl p-4 sm:p-5`}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 pb-3 mb-3 border-b border-slate-100">
          <div className="min-w-0">
            <h3 className="text-base font-bold text-slate-900 truncate">{title}</h3>
            {subtitle && <p className="text-xs text-slate-500 mt-0.5 break-all">{subtitle}</p>}
          </div>
          <button
            onClick={onClose}
            className="h-7 w-7 inline-flex items-center justify-center rounded-md border border-slate-200 text-slate-500 hover:bg-slate-50 shrink-0"
            aria-label="Close modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
};

export const EmptyState: React.FC<{ title: string; description?: string; action?: React.ReactNode }> = ({
  title,
  description,
  action,
}) => (
  <div className="flex flex-col items-center justify-center text-center border border-dashed border-slate-300 rounded-xl py-8 px-4 bg-white">
    <p className="text-sm font-semibold text-slate-800">{title}</p>
    {description && <p className="text-xs text-slate-500 mt-1 max-w-md">{description}</p>}
    {action && <div className="mt-3">{action}</div>}
  </div>
);

export const ErrorState: React.FC<{ message: string; onRetry?: () => void }> = ({ message, onRetry }) => (
  <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-xs text-red-800 flex items-center justify-between gap-3 flex-wrap">
    <span>{message}</span>
    {onRetry && <Button size="sm" variant="danger" onClick={onRetry}>Retry</Button>}
  </div>
);

export const SkeletonRows: React.FC<{ rows?: number }> = ({ rows = 4 }) => (
  <div className="flex flex-col gap-2">
    {Array.from({ length: rows }).map((_, i) => (
      <div key={i} className="h-10 rounded-lg bg-slate-100 animate-pulse" />
    ))}
  </div>
);
