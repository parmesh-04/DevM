import { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { User, Brain, Copy, Check, FileCode2 } from 'lucide-react'
import CodeBlock from './CodeBlock'
import useStore from '../store/useStore'

function timeAgo(timestamp) {
  if (!timestamp) return ''
  const seconds = Math.floor((Date.now() - timestamp) / 1000)
  if (seconds < 10) return 'just now'
  if (seconds < 60) return `${seconds}s ago`
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`
  return `${Math.floor(seconds / 3600)}h ago`
}

function MessageBubble({ message }) {
  const isUser = message.role === 'user'
  const isStreaming = message.role === 'assistant' && message.content === ''
  const isActive = message.role === 'assistant' && message.content !== '' && !message.cancelled
  const { sendMessage } = useStore()

  const [copied, setCopied] = useState(false)

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(message.content)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch (_) {}
  }

  const handleCitationClick = (filePath) => {
    sendMessage(`Explain the file ${filePath} in detail  what does it do and how does it fit into the codebase?`)
  }

  return (
    <div
      className={`flex gap-3 animate-slide-up ${isUser ? 'justify-end' : 'justify-start'}`}
    >
      {/* AI Avatar */}
      {!isUser && (
        <div className="flex-shrink-0 w-8 h-8 rounded-lg bg-gradient-to-br from-accent-indigo/20 to-accent-cyan/20 border border-white/[0.08] flex items-center justify-center mt-1">
          <Brain className="w-4 h-4 text-accent-indigo-light" />
        </div>
      )}

      {/* Message content */}
      <div
        className={`${isUser ? 'max-w-[85%] md:max-w-[80%]' : 'flex-1 max-w-[calc(100%-3rem)]'}`}
      >
        <div
          className={`relative group ${
            isUser
              ? 'bg-accent-indigo/20 border border-accent-indigo/20 rounded-2xl rounded-br-md px-4 py-3'
              : 'glass-card-sm px-4 md:px-5 py-4'
          }`}
        >
          {/* Copy button for assistant messages  appears on hover */}
          {!isUser && message.content && (
            <button
              onClick={handleCopy}
              className="absolute top-3 right-3 p-1.5 rounded-md
                opacity-0 group-hover:opacity-100 transition-opacity duration-200
                text-white/30 hover:text-white/70 hover:bg-white/[0.06]"
              title="Copy message"
            >
              {copied
                ? <Check className="w-3.5 h-3.5 text-emerald-400" />
                : <Copy className="w-3.5 h-3.5" />
              }
            </button>
          )}

          {isUser ? (
            <p className="text-white/90 text-sm leading-relaxed whitespace-pre-wrap pr-2">
              {message.content}
            </p>
          ) : isStreaming ? (
            <div className="flex items-center gap-2">
              <div className="flex gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-accent-indigo animate-bounce" style={{ animationDelay: '0ms' }} />
                <span className="w-1.5 h-1.5 rounded-full bg-accent-indigo animate-bounce" style={{ animationDelay: '150ms' }} />
                <span className="w-1.5 h-1.5 rounded-full bg-accent-indigo animate-bounce" style={{ animationDelay: '300ms' }} />
              </div>
              <span className="text-xs text-white/30">Thinking...</span>
            </div>
          ) : (
            <div className="markdown-body">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{
                  code({ node, inline, className, children, ...props }) {
                    const match = /language-(\w+)/.exec(className || '')
                    const codeStr = String(children).replace(/\n$/, '')

                    if (!inline && match) {
                      return <CodeBlock code={codeStr} language={match[1]} />
                    }
                    if (!inline && codeStr.includes('\n')) {
                      return <CodeBlock code={codeStr} language="" />
                    }
                    return <CodeBlock code={codeStr} inline />
                  },
                  a({ node, children, href, ...props }) {
                    return (
                      <a
                        href={href}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-accent-cyan hover:text-accent-cyan-light underline"
                        {...props}
                      >
                        {children}
                      </a>
                    )
                  },
                }}
              >
                {message.content}
              </ReactMarkdown>

              {/* Streaming cursor  shown while content is actively streaming */}
              {!message.cancelled && isActive && (
                <span className="inline-block w-0.5 h-4 bg-accent-indigo ml-0.5 animate-pulse align-middle" />
              )}
            </div>
          )}
        </div>

        {/* Context citations  files used for RAG retrieval */}
        {!isUser && message.contextFiles && message.contextFiles.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1.5 px-1">
            <span className="text-[10px] text-white/20 flex items-center gap-1 mr-1">
              <FileCode2 className="w-3 h-3" />
              Referenced:
            </span>
            {message.contextFiles.slice(0, 5).map((f) => (
              <button
                key={f}
                onClick={() => handleCitationClick(f)}
                title={`Ask AI about ${f}`}
                className="text-[10px] px-2 py-0.5 rounded bg-white/[0.04] border border-white/[0.06]
                  text-white/30 hover:text-accent-cyan hover:border-accent-cyan/30
                  hover:bg-accent-cyan/5 transition-all duration-150 font-mono truncate max-w-[150px]"
              >
                {f.split('/').pop()}
              </button>
            ))}
            {message.contextFiles.length > 5 && (
              <span className="text-[10px] text-white/20">
                +{message.contextFiles.length - 5} more
              </span>
            )}
          </div>
        )}

        {/* Timestamp */}
        {message.timestamp && (
          <p className={`text-[10px] text-white/20 mt-1 ${isUser ? 'text-right' : 'text-left px-1'}`}>
            {timeAgo(message.timestamp)}
          </p>
        )}
      </div>

      {/* User Avatar */}
      {isUser && (
        <div className="flex-shrink-0 w-8 h-8 rounded-lg bg-accent-indigo/20 border border-accent-indigo/20 flex items-center justify-center mt-1">
          <User className="w-4 h-4 text-accent-indigo-light" />
        </div>
      )}
    </div>
  )
}

export default MessageBubble

