import { useEffect, useState } from 'react'
import {
  Brain, Plus, Trash2, Github, ChevronLeft, ChevronRight,
  FolderCode, Hash, Calendar, Files, MessageSquare, RefreshCw,
  GitBranch,
} from 'lucide-react'
import useStore from '../store/useStore'
import FileTree from './FileTree'
import SettingsButton, { SettingsPanel } from './SettingsPanel'

function Sidebar() {
  const {
    sidebarOpen, toggleSidebar,
    repos, currentRepo,
    loadRepo, deleteRepo, reindexRepo, newSession, fetchRepos,
    appState, indexedFiles,
  } = useStore()

  // Tab state: 'repos' | 'files'
  const [activeTab, setActiveTab] = useState('repos')
  // Settings panel open state
  const [settingsOpen, setSettingsOpen] = useState(false)

  useEffect(() => {
    fetchRepos()
  }, [fetchRepos])

  // Switch to repos tab when returning to LANDING
  useEffect(() => {
    if (appState !== 'CHATTING') {
      setActiveTab('repos')
    }
  }, [appState])

  const isChatting = appState === 'CHATTING'

  return (
    <>
      {/* Sidebar panel */}
      <aside
        className={`flex-shrink-0 h-full flex flex-col bg-navy-950/60 border-r border-white/[0.06]
                     transition-all duration-300 relative z-20
                     ${sidebarOpen
                        ? 'w-[280px] fixed md:relative inset-y-0 left-0'
                        : 'w-0 overflow-hidden'
                     }`}
      >
        {/* Logo */}
        <div className="flex items-center gap-3 px-5 py-5 border-b border-white/[0.06]">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-accent-indigo to-accent-cyan flex items-center justify-center flex-shrink-0">
            <Brain className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="text-base font-bold text-white tracking-tight">DevMind</h1>
            <p className="text-[10px] text-white/30 -mt-0.5">AI Coding Assistant</p>
          </div>
        </div>

        {/* New Session button */}
        <div className="px-3 py-3">
          <button
            id="new-session-btn"
            onClick={newSession}
            className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl
                       bg-white/[0.04] border border-white/[0.08] text-sm text-white/70
                       hover:bg-white/[0.08] hover:text-white transition-all duration-200"
          >
            <Plus className="w-4 h-4" />
            New Session
          </button>
        </div>

        {/* Tab navigation (only show when chatting) */}
        {isChatting && (
          <div className="flex px-3 gap-1 mb-1">
            <button
              onClick={() => setActiveTab('repos')}
              className={`flex-1 flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-xs
                         transition-all duration-200 ${
                           activeTab === 'repos'
                             ? 'bg-accent-indigo/15 text-accent-indigo-light border border-accent-indigo/20'
                             : 'text-white/40 hover:text-white/60 hover:bg-white/[0.04]'
                         }`}
            >
              <MessageSquare className="w-3 h-3" />
              Repos
            </button>
            <button
              onClick={() => setActiveTab('files')}
              className={`flex-1 flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-xs
                         transition-all duration-200 ${
                           activeTab === 'files'
                             ? 'bg-accent-indigo/15 text-accent-indigo-light border border-accent-indigo/20'
                             : 'text-white/40 hover:text-white/60 hover:bg-white/[0.04]'
                         }`}
            >
              <Files className="w-3 h-3" />
              Files
              {indexedFiles.length > 0 && (
                <span className="text-[9px] px-1 rounded bg-white/10">
                  {indexedFiles.length}
                </span>
              )}
            </button>
          </div>
        )}

        {/* Content area */}
        <div className="flex-1 overflow-y-auto px-2">
          {/* Repos tab */}
          {activeTab === 'repos' && (
            <>
              <div className="px-3 py-2">
                <p className="text-[10px] text-white/30 uppercase tracking-wider font-medium">
                  Indexed Repositories
                </p>
              </div>

              {repos.length === 0 ? (
                /* Empty state */
                <div className="px-4 py-10 text-center">
                  <GitBranch className="w-8 h-8 text-white/10 mx-auto mb-3" />
                  <p className="text-sm text-white/30">No repositories indexed yet</p>
                  <p className="text-xs text-white/20 mt-1">Paste a GitHub URL to get started</p>
                </div>
              ) : (
                <div className="space-y-0.5">
                  {repos.map((repo) => (
                    <div
                      key={repo.repo_id}
                      className={`sidebar-item group relative ${
                        currentRepo?.repo_id === repo.repo_id ? 'active' : ''
                      }`}
                      onClick={() => loadRepo(repo)}
                    >
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium truncate">
                          {repo.repo_name || repo.repo_id}
                        </p>
                        <div className="flex items-center gap-3 mt-0.5">
                          <span className="text-[10px] text-white/25 flex items-center gap-1">
                            <Hash className="w-2.5 h-2.5" />
                            {repo.chunks_created} chunks
                          </span>
                          {repo.indexed_at && (
                            <span className="text-[10px] text-white/25 flex items-center gap-1">
                              <Calendar className="w-2.5 h-2.5" />
                              {new Date(repo.indexed_at).toLocaleDateString()}
                            </span>
                          )}
                        </div>
                      </div>

                      {/* Action buttons  revealed on hover */}
                      <div className="opacity-0 group-hover:opacity-100 flex items-center gap-0.5 transition-all duration-150">
                        {/* Re-index button */}
                        <button
                          onClick={(e) => {
                            e.stopPropagation()
                            reindexRepo(repo.repo_id, repo.repo_url)
                          }}
                          className="p-1.5 rounded-md text-white/20 hover:text-accent-cyan hover:bg-accent-cyan/10 transition-all duration-150"
                          title="Re-index this repository (picks up new commits)"
                        >
                          <RefreshCw className="w-3.5 h-3.5" />
                        </button>

                        {/* Delete button */}
                        <button
                          onClick={(e) => {
                            e.stopPropagation()
                            deleteRepo(repo.repo_id)
                          }}
                          className="p-1.5 rounded-md text-white/20 hover:text-red-400 hover:bg-red-500/10 transition-all duration-150"
                          title="Delete repository"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}

          {/* Files tab */}
          {activeTab === 'files' && isChatting && (
            <>
              <div className="px-3 py-2">
                <p className="text-[10px] text-white/30 uppercase tracking-wider font-medium">
                  Indexed Files
                </p>
              </div>
              <FileTree files={indexedFiles} />
            </>
          )}
        </div>

        {/* Bottom actions — relative so SettingsPanel can anchor absolutely inside sidebar */}
        <div className="flex-shrink-0 border-t border-white/[0.06] relative">
          {/* Settings panel — rendered here so it is clipped by the sidebar's own `relative` ancestor */}
          {settingsOpen && (
            <SettingsPanel onClose={() => setSettingsOpen(false)} />
          )}
          <div className="flex items-center justify-between px-4 py-3">
            <a
              href="https://github.com"
              target="_blank"
              rel="noopener noreferrer"
              className="p-2 rounded-lg text-white/20 hover:text-white/50 hover:bg-white/[0.05] transition-all duration-200"
              title="View on GitHub"
            >
              <Github className="w-4 h-4" />
            </a>
            {/* Settings — panel pops up above this bar, full sidebar width */}
            <SettingsButton open={settingsOpen} onToggle={() => setSettingsOpen((v) => !v)} />
          </div>
        </div>
      </aside>

      {/* Toggle button (always visible on desktop) */}
      <button
        id="toggle-sidebar-btn"
        onClick={toggleSidebar}
        className={`hidden md:flex fixed top-5 z-30 w-7 h-7 rounded-lg
                     bg-navy-800 border border-white/[0.08] text-white/40
                     hover:text-white/70 hover:bg-navy-700
                     items-center justify-center transition-all duration-300 ${
                       sidebarOpen ? 'left-[266px]' : 'left-3'
                     }`}
      >
        {sidebarOpen ? (
          <ChevronLeft className="w-4 h-4" />
        ) : (
          <ChevronRight className="w-4 h-4" />
        )}
      </button>
    </>
  )
}

export default Sidebar

