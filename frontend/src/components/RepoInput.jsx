import { useState } from 'react'
import { Brain, Sparkles, ArrowRight, Github } from 'lucide-react'
import useStore from '../store/useStore'

const EXAMPLE_REPOS = [
  { name: 'facebook/react', url: 'https://github.com/facebook/react' },
  { name: 'fastapi/fastapi', url: 'https://github.com/fastapi/fastapi' },
  { name: 'tiangolo/full-stack-fastapi-template', url: 'https://github.com/tiangolo/full-stack-fastapi-template' },
]

function RepoInput() {
  const [repoUrl, setRepoUrl] = useState('')
  const [isFocused, setIsFocused] = useState(false)
  const { ingestRepo } = useStore()

  const handleSubmit = (e) => {
    e.preventDefault()
    if (repoUrl.trim()) {
      ingestRepo(repoUrl.trim())
    }
  }

  const handleExampleClick = (url) => {
    setRepoUrl(url)
    ingestRepo(url)
  }

  return (
    <div className="flex-1 flex items-center justify-center p-8 relative z-10">
      <div className="w-full max-w-2xl animate-fade-in">
        {/* Logo */}
        <div className="text-center mb-10">
          <div className="inline-flex items-center justify-center w-20 h-20 rounded-2xl bg-gradient-to-br from-accent-indigo/20 to-accent-cyan/20 border border-white/[0.08] mb-6 glow-indigo">
            <Brain className="w-10 h-10 text-accent-indigo-light" />
          </div>
          <h1 className="text-4xl font-bold text-white mb-3 tracking-tight">
            Chat with any <span className="gradient-text">codebase</span>
          </h1>
          <p className="text-white/50 text-lg max-w-md mx-auto leading-relaxed">
            Paste a GitHub repo URL and start asking questions about the code with AI-powered understanding
          </p>
        </div>

        {/* Input Card */}
        <div className={`glass-card p-8 transition-all duration-300 ${
          isFocused ? 'border-accent-indigo/30 glow-indigo' : ''
        }`}>
          <form onSubmit={handleSubmit} className="space-y-5">
            {/* Terminal-style input */}
            <div className="relative">
              <div className="absolute left-4 top-1/2 -translate-y-1/2 flex items-center gap-2 pointer-events-none">
                <Github className="w-4 h-4 text-white/30" />
                <span className="text-accent-indigo/60 font-mono text-sm">$</span>
              </div>
              <input
                id="repo-url-input"
                type="text"
                value={repoUrl}
                onChange={(e) => setRepoUrl(e.target.value)}
                onFocus={() => setIsFocused(true)}
                onBlur={() => setIsFocused(false)}
                placeholder="https://github.com/owner/repository"
                className="terminal-input pl-16 pr-4 py-4 text-base"
                autoComplete="off"
                spellCheck="false"
              />
              {!repoUrl && (
                <span className="absolute right-4 top-1/2 -translate-y-1/2 typewriter-cursor text-white/20" />
              )}
            </div>

            {/* Submit Button */}
            <button
              id="ingest-button"
              type="submit"
              disabled={!repoUrl.trim()}
              className="btn-gradient w-full py-4 text-base flex items-center justify-center gap-2 group"
            >
              <Sparkles className="w-5 h-5 group-hover:rotate-12 transition-transform" />
              Index Repository
              <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
            </button>
          </form>

          {/* Example repos */}
          <div className="mt-6 pt-6 border-t border-white/[0.06]">
            <p className="text-white/30 text-xs uppercase tracking-wider mb-3">Try an example</p>
            <div className="flex flex-col sm:flex-row flex-wrap gap-2">
              {EXAMPLE_REPOS.map((repo) => (
                <button
                  key={repo.name}
                  onClick={() => handleExampleClick(repo.url)}
                  className="chip group w-full sm:w-auto justify-center sm:justify-start"
                >
                  <Github className="w-3.5 h-3.5 text-white/40 group-hover:text-accent-indigo-light" />
                  {repo.name}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Feature tags */}
        <div className="flex items-center justify-center gap-6 mt-8 text-xs text-white/30">
          <span className="flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400/60" />
            RAG-powered search
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-accent-indigo/60" />
            Code execution
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-accent-cyan/60" />
            Multi-language
          </span>
        </div>
      </div>
    </div>
  )
}

export default RepoInput
