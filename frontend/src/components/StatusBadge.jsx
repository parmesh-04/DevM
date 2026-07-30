import { CheckCircle, Loader2, AlertCircle, Clock } from 'lucide-react'

const STATUS_CONFIG = {
  indexed: {
    label: 'Indexed',
    className: 'badge-success',
    icon: CheckCircle,
  },
  indexing: {
    label: 'Indexing',
    className: 'badge-warning',
    icon: Loader2,
    animate: true,
  },
  error: {
    label: 'Error',
    className: 'badge-error',
    icon: AlertCircle,
  },
  pending: {
    label: 'Pending',
    className: 'badge-info',
    icon: Clock,
  },
}

function StatusBadge({ status = 'indexed' }) {
  const config = STATUS_CONFIG[status] || STATUS_CONFIG.indexed
  const Icon = config.icon

  return (
    <span className={config.className}>
      <Icon className={`w-3 h-3 ${config.animate ? 'animate-spin' : ''}`} />
      {config.label}
    </span>
  )
}

export default StatusBadge
