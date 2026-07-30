import { useState, useEffect, useRef } from 'react'
import { Settings, X, Trash2, AlertTriangle, Sliders } from 'lucide-react'
import useSettings from '../hooks/useSettings'
import useStore from '../store/useStore'

const STYLE_OPTIONS = [
  { value: 'concise',  label: 'Concise',  desc: 'Brief, to-the-point answers' },
  { value: 'balanced', label: 'Balanced', desc: 'Standard explanations' },
  { value: 'detailed', label: 'Detailed', desc: 'In-depth analysis' },
]

const CHUNK_OPTIONS = [4, 8, 16]

/* ─── Settings Panel ─────────────────────────────────────────────────────── */
/* Rendered INSIDE the sidebar (as a sibling of the bottom bar), absolutely   */
/* positioned relative to the sidebar's own `relative` ancestor.              */
export function SettingsPanel({ onClose }) {
  const {
    responseStyle, setResponseStyle,
    codeExecutionEnabled, setCodeExecutionEnabled,
    retrievalChunks, setRetrievalChunks,
  } = useSettings()

  const { clearMessages, repos, deleteRepo, newSession, showToast } = useStore()
  const [confirmClearAll, setConfirmClearAll] = useState(false)
  const panelRef = useRef(null)

  /* Close on Escape */
  useEffect(() => {
    const handler = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [onClose])

  /* Click-outside: fire after a small delay so the triggering click is ignored */
  useEffect(() => {
    const handler = (e) => {
      if (panelRef.current && !panelRef.current.contains(e.target)) {
        /* also ignore the settings button itself */
        const btn = document.getElementById('settings-btn')
        if (btn && btn.contains(e.target)) return
        onClose()
      }
    }
    const tid = setTimeout(() => document.addEventListener('mousedown', handler), 100)
    return () => { clearTimeout(tid); document.removeEventListener('mousedown', handler) }
  }, [onClose])

  const handleClearChat = () => {
    clearMessages()
    showToast('Chat history cleared', 'success')
    onClose()
  }

  const handleClearAll = async () => {
    if (!confirmClearAll) { setConfirmClearAll(true); return }
    for (const repo of repos) await deleteRepo(repo.repo_id)
    try {
      localStorage.removeItem('devmind-session')
      localStorage.removeItem('devmind-settings')
    } catch (_) {}
    newSession()
    showToast('All data cleared', 'success')
    onClose()
  }

  return (
    /*
      bottom-[52px] = height of the footer bar below (py-3 * 2 + icon ~20px ≈ 52px).
      left-0 right-0 = stretches across the full sidebar width.
      The `relative` ancestor is the <aside> in Sidebar.jsx.
    */
    <div
      ref={panelRef}
      className="absolute bottom-[52px] left-0 right-0 z-50 px-3 pb-1"
      style={{ animation: 'slideUpPanel 0.2s cubic-bezier(0.16,1,0.3,1) both' }}
    >
      <div
        className="rounded-2xl border border-white/[0.10] overflow-hidden"
        style={{
          background: 'rgba(12,14,21,0.97)',
          backdropFilter: 'blur(24px)',
          boxShadow: '0 -8px 40px rgba(0,0,0,0.55), 0 0 0 1px rgba(255,255,255,0.05)',
        }}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-3 border-b border-white/[0.07]">
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded-lg bg-accent-indigo/15 flex items-center justify-center">
              <Sliders className="w-3.5 h-3.5 text-accent-indigo-light" />
            </div>
            <span className="text-sm font-semibold text-white">Settings</span>
          </div>
          <button
            onClick={onClose}
            className="w-6 h-6 rounded-md flex items-center justify-center text-white/30
                       hover:text-white/70 hover:bg-white/[0.07] transition-all"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="px-4 py-3 space-y-4">
          {/* Response Style */}
          <div>
            <p className="text-[10px] text-white/35 uppercase tracking-widest font-semibold mb-2">
              Response Style
            </p>
            <div className="flex gap-1 p-1 rounded-xl bg-white/[0.03] border border-white/[0.06]">
              {STYLE_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  onClick={() => setResponseStyle(opt.value)}
                  title={opt.desc}
                  className={`flex-1 py-1.5 rounded-lg text-xs font-medium transition-all duration-200
                    ${responseStyle === opt.value
                      ? 'bg-accent-indigo text-white shadow-lg shadow-accent-indigo/20'
                      : 'text-white/40 hover:text-white/70 hover:bg-white/[0.05]'
                    }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          {/* Code Execution Toggle */}
          <div className="flex items-center justify-between gap-3">
            <div className="min-w-0">
              <p className="text-[10px] text-white/35 uppercase tracking-widest font-semibold">
                Code Execution
              </p>
              <p className="text-[11px] text-white/30 mt-0.5 leading-tight">
                Run AI-suggested code in sandbox
              </p>
            </div>
            <button
              onClick={() => setCodeExecutionEnabled(!codeExecutionEnabled)}
              className={`relative flex-shrink-0 rounded-full transition-all duration-300
                ${codeExecutionEnabled
                  ? 'bg-accent-indigo shadow-lg shadow-accent-indigo/30'
                  : 'bg-white/[0.10]'
                }`}
              style={{ width: 40, height: 22 }}
            >
              <span
                className={`absolute top-[3px] w-4 h-4 rounded-full bg-white shadow-md transition-all duration-300
                  ${codeExecutionEnabled ? 'left-[20px]' : 'left-[3px]'}`}
              />
            </button>
          </div>

          {/* Context Chunks */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <p className="text-[10px] text-white/35 uppercase tracking-widest font-semibold">
                Context Chunks
              </p>
              <span className="text-[10px] text-white/25">more = slower</span>
            </div>
            <div className="flex gap-1 p-1 rounded-xl bg-white/[0.03] border border-white/[0.06]">
              {CHUNK_OPTIONS.map((n) => (
                <button
                  key={n}
                  onClick={() => setRetrievalChunks(n)}
                  className={`flex-1 py-1.5 rounded-lg text-xs font-medium transition-all duration-200
                    ${retrievalChunks === n
                      ? 'bg-accent-indigo text-white shadow-lg shadow-accent-indigo/20'
                      : 'text-white/40 hover:text-white/70 hover:bg-white/[0.05]'
                    }`}
                >
                  {n}
                </button>
              ))}
            </div>
          </div>

          {/* Divider */}
          <div className="border-t border-white/[0.06]" />

          {/* Data Actions */}
          <div className="space-y-1 pb-1">
            <p className="text-[10px] text-white/35 uppercase tracking-widest font-semibold mb-2">
              Data
            </p>
            <button
              onClick={handleClearChat}
              className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs
                text-white/45 hover:text-white/75 hover:bg-white/[0.05] transition-all text-left"
            >
              <Trash2 className="w-3.5 h-3.5 flex-shrink-0 text-white/30" />
              Clear chat history
            </button>
            <button
              onClick={handleClearAll}
              className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs
                transition-all text-left border
                ${confirmClearAll
                  ? 'text-red-300 bg-red-500/10 border-red-500/25 hover:bg-red-500/15'
                  : 'text-white/45 hover:text-red-400 hover:bg-red-500/[0.07] border-transparent'
                }`}
            >
              <AlertTriangle className="w-3.5 h-3.5 flex-shrink-0" />
              {confirmClearAll ? 'Tap again to confirm — cannot be undone' : 'Clear all data'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

/* ─── Settings Button (just the icon trigger) ─────────────────────────────── */
/* open/setOpen state is LIFTED UP to Sidebar.jsx so the panel can be rendered */
/* as a sibling of the bottom bar, not inside the tiny button wrapper.          */
function SettingsButton({ open, onToggle }) {
  return (
    <button
      id="settings-btn"
      onClick={onToggle}
      className={`p-2 rounded-lg transition-all duration-200
        ${open
          ? 'text-accent-indigo-light bg-accent-indigo/15 shadow-lg shadow-accent-indigo/10'
          : 'text-white/25 hover:text-white/55 hover:bg-white/[0.05]'
        }`}
      title="Settings"
    >
      <Settings className={`w-4 h-4 transition-transform duration-300 ${open ? 'rotate-45' : ''}`} />
    </button>
  )
}

export default SettingsButton
