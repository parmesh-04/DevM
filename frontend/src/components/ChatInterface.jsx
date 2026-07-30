import { useState, useRef, useEffect } from 'react'
import {
  Send, Sparkles, Loader2, Zap, Search, Code2,
  LayoutGrid, Square, BookOpen, GitFork,
} from 'lucide-react'
import useStore from '../store/useStore'
import MessageBubble from './MessageBubble'
import StatusBadge from './StatusBadge'

const SUGGESTIONS = [
  { text: 'How does this codebase work overall?', icon: BookOpen },
  { text: 'What are the main entry points?', icon: Search },
  { text: 'What design patterns are used?', icon: LayoutGrid },
  { text: 'How does authentication work?', icon: Zap },
  { text: 'Explain the folder structure', icon: GitFork },
  { text: 'Generate a new feature based on existing patterns', icon: Code2 },
]

function ChatInterface() {
  const [input, setInput] = useState('')
  const messagesEndRef = useRef(null)
  const inputRef = useRef(null)
  const {
    messages, isStreaming, sendMessage, cancelStream,
    currentRepo, isLoadingRepo,
  } = useStore()

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // Focus input on mount
  useEffect(() => {
    if (!isLoadingRepo) {
      inputRef.current?.focus()
    }
  }, [isLoadingRepo])

  const handleSubmit = (e) => {
    e.preventDefault()
    const msg = input.trim()
    if (!msg || isStreaming) return
    setInput('')
    sendMessage(msg)
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit(e)
    }
  }

  const handleSuggestion = (text) => {
    if (isStreaming) return
    sendMessage(text)
  }

  // Loading state while switching repos
  if (isLoadingRepo) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center gap-4 relative z-10">
        <Loader2 className="w-8 h-8 text-accent-indigo/60 animate-spin" />
        <p className="text-sm text-white/40">Loading repository context...</p>
      </div>
    )
  }

  return (
    <div className="flex-1 flex flex-col min-h-0 relative z-10">
      {/* Top bar */}
      <div className="flex-shrink-0 flex items-center justify-between px-4 md:px-6 py-3 border-b border-white/[0.06] bg-navy-900/80 backdrop-blur-sm">
        <div className="flex items-center gap-3 min-w-0">
          <h2 className="text-sm font-semibold text-white truncate">
            {currentRepo?.repo_name || 'Repository'}
          </h2>
          <StatusBadge status="indexed" />
        </div>

        <div className="flex items-center gap-3 md:gap-4 text-xs text-white/40 flex-shrink-0">
          {currentRepo?.files_indexed > 0 && (
            <span className="hidden sm:inline">{currentRepo.files_indexed} files</span>
          )}
          {currentRepo?.chunks_created > 0 && (
            <span className="hidden sm:inline">{currentRepo.chunks_created} chunks</span>
          )}
        </div>
      </div>

      {/* Messages area */}
      <div className="flex-1 overflow-y-auto px-4 md:px-6 py-6 space-y-6">
        {messages.length === 0 ? (
          /* Empty / welcome state */
          <div className="flex flex-col items-center justify-center h-full text-center py-10 md:py-20">
            <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-accent-indigo/10 to-accent-cyan/10 border border-white/[0.06] flex items-center justify-center mb-6">
              <Sparkles className="w-8 h-8 text-accent-indigo/40" />
            </div>
            <h3 className="text-lg font-semibold text-white/70 mb-2">
              Start exploring the codebase
            </h3>
            <p className="text-sm text-white/30 max-w-sm mb-8 leading-relaxed">
              Ask questions about the code, find functions, or generate new code matching the repo's style
            </p>

            {/* Suggestion cards  2-col grid on desktop, hidden on mobile to save space */}
            <div className="hidden md:grid grid-cols-2 gap-2 max-w-xl w-full">
              {SUGGESTIONS.map((s) => {
                const Icon = s.icon
                return (
                  <button
                    key={s.text}
                    onClick={() => handleSuggestion(s.text)}
                    className="chip text-left px-4 py-3 flex items-start gap-2.5 h-auto"
                  >
                    <Icon className="w-4 h-4 text-accent-indigo/50 flex-shrink-0 mt-0.5" />
                    <span className="text-xs leading-snug">{s.text}</span>
                  </button>
                )
              })}
            </div>

            {/* Mobile: show only 2 suggestions as compact chips */}
            <div className="flex md:hidden flex-wrap gap-2 justify-center max-w-sm">
              {SUGGESTIONS.slice(0, 2).map((s) => (
                <button
                  key={s.text}
                  onClick={() => handleSuggestion(s.text)}
                  className="chip text-xs px-3 py-2"
                >
                  {s.text}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg, i) => (
            <MessageBubble key={msg.id || i} message={msg} />
          ))
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Input area */}
      <div className="flex-shrink-0 px-4 md:px-6 pb-4 md:pb-6 pt-3">
        {/* Stop generating button  shown when streaming */}
        {isStreaming && (
          <div className="flex justify-center mb-3">
            <button
              onClick={cancelStream}
              className="flex items-center gap-2 px-4 py-2 text-sm text-white/50
                border border-white/10 rounded-lg hover:border-red-500/50
                hover:text-red-400 hover:bg-red-500/5 transition-all duration-200
                min-h-[44px]"
            >
              <Square className="w-3.5 h-3.5" />
              Stop generating
            </button>
          </div>
        )}

        {/* Suggestion chips (show when there are messages but not streaming) */}
        {messages.length > 0 && !isStreaming && (
          <div className="hidden md:flex flex-wrap gap-1.5 mb-3">
            {SUGGESTIONS.slice(0, 3).map((s) => (
              <button
                key={s.text}
                onClick={() => handleSuggestion(s.text)}
                className="chip text-[11px]"
              >
                {s.text}
              </button>
            ))}
          </div>
        )}

        <form onSubmit={handleSubmit} className="relative">
          <textarea
            ref={inputRef}
            id="chat-input"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask anything about this codebase..."
            rows={1}
            className="terminal-input pr-14 py-4 resize-none min-h-[56px] max-h-40
                       text-base md:text-sm"
            style={{
              height: Math.min(160, Math.max(56, input.split('\n').length * 24 + 32)) + 'px',
            }}
            disabled={isStreaming}
          />
          <button
            id="send-button"
            type="submit"
            disabled={!input.trim() || isStreaming}
            className="absolute right-3 bottom-3 w-10 h-10 md:w-9 md:h-9 rounded-lg
                       bg-accent-indigo/20 text-accent-indigo-light
                       hover:bg-accent-indigo/30 disabled:opacity-30 disabled:cursor-not-allowed
                       flex items-center justify-center transition-all duration-200
                       min-w-[44px] min-h-[44px] md:min-w-0 md:min-h-0"
          >
            {isStreaming ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Send className="w-4 h-4" />
            )}
          </button>
        </form>

        <p className="text-[10px] text-white/20 text-center mt-2 hidden md:block">
          DevMind uses Gemini AI  responses may not always be accurate. Always verify generated code.
        </p>
      </div>
    </div>
  )
}

export default ChatInterface

