import { useState } from 'react'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { atomDark } from 'react-syntax-highlighter/dist/esm/styles/prism'
import { Copy, Check, Play, Loader2, Terminal } from 'lucide-react'
import useStore from '../store/useStore'

// Language display names + colors
const LANG_CONFIG = {
  python: { name: 'Python', color: '#3776ab' },
  javascript: { name: 'JavaScript', color: '#f7df1e' },
  typescript: { name: 'TypeScript', color: '#3178c6' },
  jsx: { name: 'JSX', color: '#61dafb' },
  tsx: { name: 'TSX', color: '#3178c6' },
  go: { name: 'Go', color: '#00add8' },
  java: { name: 'Java', color: '#ed8b00' },
  cpp: { name: 'C++', color: '#00599c' },
  c: { name: 'C', color: '#a8b9cc' },
  rust: { name: 'Rust', color: '#ce412b' },
  bash: { name: 'Bash', color: '#4eaa25' },
  shell: { name: 'Shell', color: '#4eaa25' },
  json: { name: 'JSON', color: '#292929' },
  yaml: { name: 'YAML', color: '#cb171e' },
  html: { name: 'HTML', color: '#e34f26' },
  css: { name: 'CSS', color: '#1572b6' },
  sql: { name: 'SQL', color: '#e38c00' },
}

const EXECUTABLE_LANGS = ['python', 'javascript', 'bash', 'shell']

// Custom style overrides for atomDark
const customStyle = {
  ...atomDark,
  'pre[class*="language-"]': {
    ...atomDark['pre[class*="language-"]'],
    background: 'rgba(0, 0, 0, 0.3)',
    margin: 0,
    padding: '1rem',
    fontSize: '0.8125rem',
    lineHeight: '1.6',
    borderRadius: 0,
  },
  'code[class*="language-"]': {
    ...atomDark['code[class*="language-"]'],
    background: 'none',
    fontSize: '0.8125rem',
  },
}

function CodeBlock({ code, language = '', inline = false }) {
  const [copied, setCopied] = useState(false)
  const [isRunning, setIsRunning] = useState(false)
  const [execResult, setExecResult] = useState(null)
  const { executeCode } = useStore()

  const lang = language?.toLowerCase() || ''
  const langConfig = LANG_CONFIG[lang]
  const isExecutable = EXECUTABLE_LANGS.includes(lang)

  const handleCopy = async () => {
    await navigator.clipboard.writeText(code)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  const handleRun = async () => {
    setIsRunning(true)
    setExecResult(null)
    try {
      const execLang = lang === 'shell' ? 'bash' : lang
      const result = await executeCode(code, execLang)
      setExecResult(result)
    } catch (err) {
      setExecResult({ stdout: '', stderr: 'Execution failed', exit_code: 1, execution_time_ms: 0 })
    } finally {
      setIsRunning(false)
    }
  }

  if (inline) {
    return (
      <code className="bg-white/[0.08] px-1.5 py-0.5 rounded text-sm font-mono text-accent-cyan-light">
        {code}
      </code>
    )
  }

  return (
    <div className="rounded-xl overflow-hidden border border-white/[0.06] my-3 group">
      {/* Header bar */}
      <div className="flex items-center justify-between px-4 py-2 bg-white/[0.03] border-b border-white/[0.06]">
        {/* Language label */}
        <div className="flex items-center gap-2">
          {langConfig && (
            <span
              className="w-2.5 h-2.5 rounded-full"
              style={{ backgroundColor: langConfig.color }}
            />
          )}
          <span className="text-xs font-mono text-white/50">
            {langConfig?.name || lang || 'code'}
          </span>
        </div>

        {/* Action buttons */}
        <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity duration-200">
          {isExecutable && (
            <button
              id={`run-code-${lang}`}
              onClick={handleRun}
              disabled={isRunning}
              className="flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs
                         bg-emerald-500/10 text-emerald-400 border border-emerald-500/20
                         hover:bg-emerald-500/20 transition-colors disabled:opacity-50"
            >
              {isRunning ? (
                <Loader2 className="w-3 h-3 animate-spin" />
              ) : (
                <Play className="w-3 h-3" />
              )}
              Run
            </button>
          )}
          <button
            onClick={handleCopy}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs
                       text-white/40 hover:text-white/70 hover:bg-white/[0.06]
                       transition-colors"
          >
            {copied ? (
              <><Check className="w-3 h-3 text-emerald-400" /> Copied</>
            ) : (
              <><Copy className="w-3 h-3" /> Copy</>
            )}
          </button>
        </div>
      </div>

      {/* Code content */}
      <SyntaxHighlighter
        language={lang || 'text'}
        style={customStyle}
        showLineNumbers={code.split('\n').length > 3}
        wrapLongLines
        lineNumberStyle={{
          color: 'rgba(255,255,255,0.15)',
          fontSize: '0.75rem',
          paddingRight: '1rem',
          minWidth: '2.5rem',
        }}
      >
        {code}
      </SyntaxHighlighter>

      {/* Execution result */}
      {execResult && (
        <div className="border-t border-white/[0.06] animate-slide-up">
          <div className="flex items-center gap-2 px-4 py-1.5 bg-black/20">
            <Terminal className="w-3 h-3 text-white/30" />
            <span className="text-xs text-white/30">Output</span>
            <span className={`text-xs ${
              execResult.exit_code === 0 ? 'text-emerald-400' : 'text-red-400'
            }`}>
              exit: {execResult.exit_code}
            </span>
            <span className="text-xs text-white/20 ml-auto">
              {execResult.execution_time_ms}ms
            </span>
          </div>
          <div className="px-4 py-3 bg-black/30 font-mono text-xs max-h-48 overflow-auto">
            {execResult.stdout && (
              <pre className="text-emerald-300/80 whitespace-pre-wrap">{execResult.stdout}</pre>
            )}
            {execResult.stderr && (
              <pre className="text-red-400/80 whitespace-pre-wrap mt-1">{execResult.stderr}</pre>
            )}
            {!execResult.stdout && !execResult.stderr && (
              <span className="text-white/20 italic">No output</span>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export default CodeBlock
