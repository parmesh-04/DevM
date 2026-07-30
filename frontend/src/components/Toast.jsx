import { useEffect } from 'react'
import { X, CheckCircle, AlertCircle } from 'lucide-react'
import useStore from '../store/useStore'

function ToastItem({ toast }) {
  const { dismissToast } = useStore()
  const isError = toast.type === 'error'

  return (
    <div
      className={`flex items-start gap-3 px-4 py-3 rounded-xl border backdrop-blur-sm
        shadow-lg animate-slide-up transition-all duration-300
        ${isError
          ? 'bg-red-950/80 border-red-500/30 text-red-200'
          : 'bg-emerald-950/80 border-emerald-500/30 text-emerald-200'
        }`}
      role="alert"
    >
      <div className="flex-shrink-0 mt-0.5">
        {isError
          ? <AlertCircle className="w-4 h-4 text-red-400" />
          : <CheckCircle className="w-4 h-4 text-emerald-400" />
        }
      </div>
      <p className="flex-1 text-sm leading-snug">{toast.message}</p>
      <button
        onClick={() => dismissToast(toast.id)}
        className="flex-shrink-0 p-0.5 rounded hover:bg-white/10 transition-colors ml-2"
        aria-label="Dismiss notification"
      >
        <X className="w-3.5 h-3.5 opacity-60 hover:opacity-100" />
      </button>
    </div>
  )
}

function Toast() {
  const { toasts } = useStore()

  if (toasts.length === 0) return null

  return (
    <div
      className="fixed bottom-6 right-6 z-50 flex flex-col gap-2 max-w-sm w-full pointer-events-none"
      aria-live="polite"
    >
      {toasts.map((toast) => (
        <div key={toast.id} className="pointer-events-auto">
          <ToastItem toast={toast} />
        </div>
      ))}
    </div>
  )
}

export default Toast
