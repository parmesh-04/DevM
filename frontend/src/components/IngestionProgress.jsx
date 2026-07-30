import { useEffect, useState } from 'react'
import { GitBranch, Code2, Brain, CheckCircle, AlertCircle, Loader2 } from 'lucide-react'
import useStore from '../store/useStore'

const STEPS = [
  {
    key: 'cloning',
    label: 'Cloning repository',
    icon: GitBranch,
    detail: 'Downloading source code from GitHub...',
  },
  {
    key: 'parsing',
    label: 'Parsing code structure',
    icon: Code2,
    detail: 'Analyzing functions, classes, and modules...',
  },
  {
    key: 'embedding',
    label: 'Generating embeddings',
    icon: Brain,
    detail: 'Creating vector representations for search...',
  },
  {
    key: 'complete',
    label: 'Ready to chat',
    icon: CheckCircle,
    detail: 'Your codebase is fully indexed!',
  },
]

function IngestionProgress() {
  const { ingestionProgress } = useStore()
  const [animatedStep, setAnimatedStep] = useState(0)

  const currentStatus = ingestionProgress?.status || 'cloning'
  const currentDetail = ingestionProgress?.detail || ''
  const progress = ingestionProgress?.progress || 0

  // Determine current step index
  const currentStepIndex = STEPS.findIndex(s => s.key === currentStatus)

  useEffect(() => {
    if (currentStepIndex >= 0) {
      const timer = setTimeout(() => setAnimatedStep(currentStepIndex), 200)
      return () => clearTimeout(timer)
    }
  }, [currentStepIndex])

  const isError = currentStatus === 'error'

  return (
    <div className="flex-1 flex items-center justify-center p-8 relative z-10">
      <div className="w-full max-w-lg animate-fade-in">
        {/* Header */}
        <div className="text-center mb-10">
          <h2 className="text-2xl font-bold text-white mb-2">
            {isError ? 'Indexing Failed' : 'Indexing Repository'}
          </h2>
          <p className="text-white/50">
            {isError ? 'Something went wrong during indexing' : 'This may take a minute for large repos'}
          </p>
        </div>

        {/* Progress Card */}
        <div className="glass-card p-8">
          {/* Progress bar */}
          {!isError && (
            <div className="mb-8">
              <div className="h-1.5 bg-white/[0.06] rounded-full overflow-hidden">
                <div
                  className="h-full rounded-full transition-all duration-700 ease-out"
                  style={{
                    width: `${progress * 100}%`,
                    background: 'linear-gradient(90deg, #6366f1, #06b6d4)',
                  }}
                />
              </div>
              <div className="flex justify-between mt-2 text-xs text-white/30">
                <span>{Math.round(progress * 100)}%</span>
                {ingestionProgress?.chunks_created > 0 && (
                  <span>{ingestionProgress.chunks_created} chunks</span>
                )}
              </div>
            </div>
          )}

          {/* Steps */}
          <div className="space-y-1">
            {STEPS.map((step, index) => {
              const Icon = step.icon
              const isActive = index === animatedStep && !isError
              const isCompleted = index < animatedStep && !isError
              const isFuture = index > animatedStep || isError

              return (
                <div
                  key={step.key}
                  className={`flex items-start gap-4 p-3 rounded-xl transition-all duration-300 ${
                    isActive ? 'bg-accent-indigo/[0.08]' : ''
                  }`}
                >
                  {/* Step indicator */}
                  <div className={`flex-shrink-0 w-10 h-10 rounded-xl flex items-center justify-center transition-all duration-500 ${
                    isCompleted
                      ? 'bg-emerald-500/20 text-emerald-400'
                      : isActive
                        ? 'bg-accent-indigo/20 text-accent-indigo-light step-active'
                        : 'bg-white/[0.04] text-white/20'
                  }`}>
                    {isCompleted ? (
                      <CheckCircle className="w-5 h-5" />
                    ) : isActive ? (
                      <Loader2 className="w-5 h-5 animate-spin" />
                    ) : (
                      <Icon className="w-5 h-5" />
                    )}
                  </div>

                  {/* Step content */}
                  <div className="flex-1 pt-1">
                    <p className={`text-sm font-medium transition-colors duration-300 ${
                      isCompleted
                        ? 'text-emerald-400'
                        : isActive
                          ? 'text-white'
                          : 'text-white/30'
                    }`}>
                      {step.label}
                    </p>
                    {(isActive || isCompleted) && (
                      <p className="text-xs text-white/40 mt-0.5 animate-fade-in">
                        {isActive ? (currentDetail || step.detail) : step.detail}
                      </p>
                    )}
                  </div>

                  {/* Connecting line */}
                  {index < STEPS.length - 1 && (
                    <div className={`absolute left-[2.85rem] mt-10 w-px h-4 transition-colors duration-500 ${
                      isCompleted ? 'bg-emerald-500/30' : 'bg-white/[0.06]'
                    }`} style={{ display: 'none' }} />
                  )}
                </div>
              )
            })}
          </div>

          {/* Error state */}
          {isError && (
            <div className="mt-6 p-4 bg-red-500/10 border border-red-500/20 rounded-xl animate-fade-in">
              <div className="flex items-start gap-3">
                <AlertCircle className="w-5 h-5 text-red-400 flex-shrink-0 mt-0.5" />
                <div>
                  <p className="text-sm text-red-400 font-medium">Error</p>
                  <p className="text-xs text-red-400/70 mt-1">{currentDetail}</p>
                </div>
              </div>
            </div>
          )}

          {/* Stats */}
          {ingestionProgress && ingestionProgress.files_indexed > 0 && (
            <div className="mt-6 pt-4 border-t border-white/[0.06] flex gap-6">
              <div>
                <p className="text-lg font-bold text-white">{ingestionProgress.files_indexed}</p>
                <p className="text-xs text-white/40">Files</p>
              </div>
              <div>
                <p className="text-lg font-bold text-white">{ingestionProgress.chunks_created}</p>
                <p className="text-xs text-white/40">Chunks</p>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

export default IngestionProgress
